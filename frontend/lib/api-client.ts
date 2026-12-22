import { getAccessToken } from "./auth-client";
import { enumText, refusalText } from "./server-text";
import { API_BASE } from "./api-base";

/** Authenticated JSON request against the SIRALOOM API; throws with the server's detail on failure. */
export async function apiJson<T = any>(path: string, init?: RequestInit): Promise<T> {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...(init?.body ? { "Content-Type": "application/json" } : {}), ...(init?.headers ?? {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
  });
  const text = await response.text();
  let body: any = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!response.ok) {
    throw new Error(refusalText(body, response.status));
  }
  return body as T;
}

/** A code as readable words, in the language of the page. */
export const prettyLabel = (v: unknown) => v == null || v === "" ? "—" : enumText(v) ?? englishLabel(v);
const englishLabel = (v: unknown) => v == null || v === "" ? "—" : String(v).toLowerCase().replaceAll("_", " ").replace(/\b\w/g, x => x.toUpperCase());
