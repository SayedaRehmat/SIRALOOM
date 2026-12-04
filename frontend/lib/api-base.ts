/**
 * SIRALOOM API base URL.
 *
 * Packaged installations serve the API and web client from one origin behind the
 * bundled reverse proxy, so the default is the relative path `/api/v1` and one
 * frontend image works for every laboratory. Development and split-origin hosted
 * deployments set NEXT_PUBLIC_SIRALOOM_API_BASE at build time.
 */
export const apiBase = (process.env.NEXT_PUBLIC_SIRALOOM_API_BASE || "/api/v1").replace(/\/$/, "");
export const API_BASE = apiBase;
