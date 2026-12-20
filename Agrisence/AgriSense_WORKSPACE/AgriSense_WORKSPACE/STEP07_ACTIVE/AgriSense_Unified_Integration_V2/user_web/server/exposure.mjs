/**
 * Where the notebook is willing to be reachable, decided before a socket is opened.
 *
 * The Term-1 local profile is a loopback process: the browser and the BFF are on one
 * machine, and the farm's bearer token never leaves it. A bind on a network interface is a
 * different product decision, so it is refused unless the operator says so explicitly
 * (`NOTEBOOK_ALLOW_NON_LOOPBACK=1`) *and* names the hosts it may answer — the default
 * loopback allowlist is not a licence to answer a LAN address.
 */
export const LOOPBACK = new Set(["127.0.0.1", "::1", "localhost", "[::1]"]);
export const DEFAULT_PORT = 5198;
export const DEFAULT_ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]"];

export class ExposureRefused extends Error {}

/** Normalise the bind address the way Node will use it. */
export function normaliseHost(value) {
  const raw = String(value ?? "").trim();
  if (!raw) return "";
  if (raw.startsWith("[") && raw.endsWith("]")) return raw.slice(1, -1);
  return raw;
}

export function isLoopback(host) {
  const bare = normaliseHost(host);
  return bare === "::1" || bare.startsWith("127.") || bare.endsWith(".localhost")
    || bare === "localhost" || bare === "0:0:0:0:0:0:0:1";
}

/**
 * @returns {{ host: string, port: number, allowedHosts: string[], nonLoopback: boolean }}
 * @throws {ExposureRefused} when the environment asks for an exposure it did not authorise
 */
export function resolveExposure(env = process.env) {
  const requested = env.NOTEBOOK_HOST === undefined ? "127.0.0.1" : String(env.NOTEBOOK_HOST);
  const host = normaliseHost(requested);
  if (!host) throw new ExposureRefused("NOTEBOOK_HOST is empty");

  const portText = env.NOTEBOOK_PORT === undefined ? String(DEFAULT_PORT) : String(env.NOTEBOOK_PORT);
  const port = Number(portText);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new ExposureRefused(`NOTEBOOK_PORT is not a port: ${portText}`);
  }

  const explicitHosts = env.NOTEBOOK_ALLOWED_HOSTS === undefined
    ? null
    : String(env.NOTEBOOK_ALLOWED_HOSTS).split(",").map((entry) => entry.trim()).filter(Boolean);
  const allowedHosts = explicitHosts ?? [...DEFAULT_ALLOWED_HOSTS];
  if (!allowedHosts.length) throw new ExposureRefused("NOTEBOOK_ALLOWED_HOSTS is empty");

  const nonLoopback = !isLoopback(host);
  if (nonLoopback) {
    if (env.NOTEBOOK_ALLOW_NON_LOOPBACK !== "1") {
      throw new ExposureRefused(
        `refusing to bind ${host}: the Term-1 local profile is loopback-only. ` +
        "Set NOTEBOOK_ALLOW_NON_LOOPBACK=1 and NOTEBOOK_ALLOWED_HOSTS to authorise it, " +
        "or put a reverse proxy in front of a loopback process.");
    }
    if (!explicitHosts || !explicitHosts.length) {
      throw new ExposureRefused(
        `refusing to bind ${host}: a non-loopback bind must name the hosts it may answer ` +
        "in NOTEBOOK_ALLOWED_HOSTS; the loopback default is not that authorisation");
    }
  }
  return { host, port, allowedHosts, nonLoopback };
}

/** The origin this process will be reachable at, for the log line and for the BFF's Host check. */
export function localOrigin(exposure) {
  const host = exposure.nonLoopback
    ? exposure.host
    : (exposure.host.includes(":") ? `[${exposure.host}]` : exposure.host);
  return `http://${host}:${exposure.port}`;
}
