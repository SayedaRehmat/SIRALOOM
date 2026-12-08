/**
 * SIRALOOM API base URL.
 *
 * Packaged installations serve the API and web client from one origin behind the
 * bundled reverse proxy, so the default is the relative path `/api/v1` and one
 * frontend image works for every laboratory. Development and split-origin hosted
 * deployments set NEXT_PUBLIC_SIRALOOM_API_BASE at build time.
 *
 * NEXT_PUBLIC_SIRALOOM_API_BASE_OVERRIDE (committed in .env.production for the hosted web client)
 * takes precedence: the hosted client reaches the laboratory API through the same-origin
 * /api/v1 path that vercel.json forwards, whatever API URL an older project setting holds.
 */
export const apiBase = (
  process.env.NEXT_PUBLIC_SIRALOOM_API_BASE_OVERRIDE || process.env.NEXT_PUBLIC_SIRALOOM_API_BASE || "/api/v1"
).replace(/\/$/, "");
export const API_BASE = apiBase;
