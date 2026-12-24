import type { AccountView, FarmRecordView, TeamMemberView } from "../api/contract";
import { BENCH_FARM } from "./bench";

/** The practice bench has its own farm and plot. It is never listed among a grower's farms. */
export const isPractice = (farm: string | null | undefined): boolean => farm === BENCH_FARM;

/**
 * Whether the account holds one permission in one place, from the farm's own answer about this
 * account. It decides what the page offers; the farm decides again on every request.
 */
export function mayDo(account: AccountView | null, permission: string, farm = "*", plot: string | null = null): boolean {
  return (account?.scopes ?? []).some((scope) => scope.permissions.includes(permission)
    && (scope.farm === "*" ? !scope.plot : scope.farm === farm && (!scope.plot || scope.plot === plot)));
}

/**
 * The role the farm gives this account in one place, for a label only. The farm works out each of
 * its rows from every membership that covers it, so the row closest to the place is its answer and
 * nothing is ranked here. Null when no row covers the place, or when the closest rows disagree.
 */
export function roleAt(account: AccountView | null, farm: string, plot: string | null): string | null {
  for (const [atFarm, atPlot] of [[farm, plot], [farm, null], ["*", null]] as const) {
    const roles = new Set((account?.scopes ?? []).filter((scope) => scope.farm === atFarm && (scope.plot ?? null) === atPlot).map((scope) => scope.role));
    if (roles.size) return roles.size === 1 ? [...roles][0]! : null;
  }
  return null;
}

/** A crop can only be recorded where at least one account is a member of the farm or the plot. */
export const hasMember = (team: TeamMemberView[], farm: string, plot: string): boolean =>
  team.some((row) => !row.revokedAt && row.farm === farm && (!row.plot || row.plot === plot));

export const sameName = (left: string | null | undefined, right: string): boolean =>
  (left ?? "").trim().replace(/\s+/g, " ").toLocaleLowerCase() === right.trim().replace(/\s+/g, " ").toLocaleLowerCase();

/** The farm's own form for a code: small Latin letters, digits and single marks. */
export const CODE = /^[a-z0-9][a-z0-9._-]{0,63}$/;

/** A code for a new farm or plot. A name with no Latin letters gets a short random one. */
export function codeFor(name: string, kind: "farm" | "plot", taken: string[]): string {
  const random = () => Array.from(crypto.getRandomValues(new Uint8Array(3)), (byte) => byte.toString(16).padStart(2, "0")).join("");
  const plain = name.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);
  const mostly = plain.replace(/-/g, "").length * 2 >= name.replace(/\s/g, "").length;
  const base = mostly && plain.length > 1 && !plain.startsWith("synthetic") ? plain : `${kind}-${random()}`;
  return taken.includes(base) ? `${base}-${random()}` : base;
}

/** Places offered by country name. Every other time zone the browser knows stays available. */
export const ZONES: readonly [zone: string, region: string][] = [
  ["Africa/Cairo", "EG"], ["Africa/Algiers", "DZ"], ["Asia/Bahrain", "BH"], ["Asia/Baghdad", "IQ"],
  ["Asia/Amman", "JO"], ["Asia/Kuwait", "KW"], ["Asia/Beirut", "LB"], ["Africa/Tripoli", "LY"],
  ["Africa/Casablanca", "MA"], ["Asia/Muscat", "OM"], ["Asia/Gaza", "PS"], ["Asia/Qatar", "QA"],
  ["Asia/Riyadh", "SA"], ["Africa/Khartoum", "SD"], ["Asia/Damascus", "SY"], ["Africa/Tunis", "TN"],
  ["Asia/Dubai", "AE"], ["Asia/Aden", "YE"]
];

/** The zone if the browser knows it, and otherwise nothing. Nothing stands in for it here. */
export function knownZone(zone: string | null | undefined): string | null {
  if (!zone) return null;
  try { new Intl.DateTimeFormat("en", { timeZone: zone }); return zone; } catch { return null; }
}

export function zoneName(zone: string | null | undefined, locale: string): string {
  const region = ZONES.find(([entry]) => entry === zone)?.[1];
  if (region) {
    try { return new Intl.DisplayNames([locale], { type: "region" }).of(region) ?? zone!; } catch { /* named below */ }
  }
  return (zone ?? "").replace(/_/g, " ");
}

export function otherZones(kept: string): string[] {
  const known = new Set(ZONES.map(([zone]) => zone));
  const listed = (Intl as unknown as { supportedValuesOf?: (key: string) => string[] }).supportedValuesOf?.("timeZone") ?? [];
  return [...new Set([...listed, "UTC", ...(kept ? [kept] : [])])].filter((zone) => !known.has(zone)).sort();
}

export function zoneHere(): string {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return ZONES.some(([entry]) => entry === zone) ? zone : "";
}

export type PlaceLabel = { farm: string; plot: string | null; title: string; sub: string; environment: "open_field" | "greenhouse" | null };

/** Every concrete plot in the farm's own list. */
export function plotsOf(farms: FarmRecordView[]): PlaceLabel[] {
  return farms.flatMap((farm) => (farm.plots ?? []).map((plot) => ({
    farm: farm.farm, plot: plot.plot, title: plot.label ?? plot.plot, sub: farm.label ?? farm.farm, environment: plot.environment })));
}
