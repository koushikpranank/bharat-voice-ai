// Server-only: never import this module into browser source.
export function workspaceCredential(environment) {
  if (environment.STUDIO_API_KEY?.trim()) return environment.STUDIO_API_KEY.trim();
  try {
    const keys = JSON.parse(environment.API_KEYS || "{}");
    const admins = Object.entries(keys).filter(([, principal]) => principal.role === "admin");
    if (admins.length === 1) return admins[0][0];
  } catch {}
  throw new Error("Configure the server's STUDIO_API_KEY, or one admin entry in API_KEYS. Run scripts/bootstrap.py first.");
}

export function localWorkspaceRequest(headers) {
  const host = headers.host;
  if (typeof host !== "string" || !/^(localhost|127\.0\.0\.1|\[::1\]):\d+$/.test(host)) return false;
  if (headers["sec-fetch-site"] === "cross-site") return false;
  return headers.origin === undefined || headers.origin === `http://${host}`;
}
