import { getAccessToken } from "./auth-client";
import { enumText, refusalText } from "./server-text";
import { englishLabel } from "./enum-labels";
import { API_BASE } from "./api-base";

/** Authenticated request against the SIRALOOM API; throws with the server's detail on failure. A text body is JSON; a form or a piece of a file keeps its own type. */
export async function apiJson<T = any>(path: string, init?: RequestInit): Promise<T> {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...(typeof init?.body === "string" ? { "Content-Type": "application/json" } : {}), ...(init?.headers ?? {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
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

