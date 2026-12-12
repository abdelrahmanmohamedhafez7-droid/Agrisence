/**
 * Typed source errors. The UI renders these explicitly; none of them triggers a
 * fallback to another source.
 */

export class SourceError extends Error {
  constructor(message, code = "SOURCE_ERROR", details = null) {
    super(message);
    this.name = "SourceError";
    this.code = code;
    this.details = details;
  }
}

export const ERROR_CODES = Object.freeze({
  PROFILE_DISABLED: "PROFILE_DISABLED",
  PROFILE_UNAVAILABLE: "PROFILE_UNAVAILABLE",
  UNKNOWN_ENDPOINT: "UNKNOWN_ENDPOINT",
  INVALID_IDENTIFIER: "INVALID_IDENTIFIER",
  FORBIDDEN_METHOD: "FORBIDDEN_METHOD",
  FORBIDDEN_QUERY: "FORBIDDEN_QUERY",
  NON_LOOPBACK_ORIGIN: "NON_LOOPBACK_ORIGIN",
  REDIRECT_REFUSED: "REDIRECT_REFUSED",
  HTTP_STATUS: "HTTP_STATUS",
  NETWORK: "NETWORK",
  ABORTED: "ABORTED",
  STALE_RESPONSE: "STALE_RESPONSE",
  FORBIDDEN_CONVERSION: "FORBIDDEN_CONVERSION",
  CONFIG_INVALID: "CONFIG_INVALID",
  INVALID_RESPONSE: "INVALID_RESPONSE",
  UNPINNED_CONTRACT: "UNPINNED_CONTRACT",
  INVALID_ISOLATION: "INVALID_ISOLATION"
});

export function httpError(status, url) {
  return new SourceError(`backend returned HTTP ${status} for ${url}`, ERROR_CODES.HTTP_STATUS, { status, url });
}
