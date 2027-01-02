// Arabic for the sentences the server writes itself (automatic ACMG reasons, system checks, notices).
// The stored text stays English because it is part of the signed record; only the display is translated.
// A sentence without a rule is shown as it is, so nothing is hidden. tests: server-text.test.mjs
import type { AppLanguage } from "./i18n";
import { SERVER_TEXT_RULES } from "./server-text-rules.mjs";
import { oneSpelling, translateWith } from "./server-text-rules.mjs";
import { ENUM_AR } from "./enum-labels";

const word = (code: string) => ENUM_AR[code.trim().toUpperCase()] ?? ENUM_AR[code.trim().toUpperCase().replaceAll(" ", "_")] ?? code;

export function serverText(language: AppLanguage, value: unknown): string {
  const text = value == null ? "" : oneSpelling(String(value));
  return language === "ar" ? translateWith(SERVER_TEXT_RULES, text, word) : text;
}

/** The Arabic name of a code when the page is Arabic; undefined when there is none. */
export function enumText(value: unknown): string | undefined {
  const arabic = typeof document !== "undefined" && document.documentElement.lang === "ar";
  return arabic ? ENUM_AR[String(value).trim().toUpperCase().replaceAll(" ", "_")] : undefined;
}

/** The reason of a refused request, in the language of the page. */
export function errorText(value: unknown): string {
  const arabic = typeof document !== "undefined" && document.documentElement.lang === "ar";
  return serverText(arabic ? "ar" : "en", value);
}

/** "Input should be less than or equal to 100" helps nobody without the name of the field. */
function fieldRefusal(item: any): string {
  const message = String(item?.msg ?? "").replace(/^Value error, /, "");
  if (!/^(Input should|String should|Field required|List should|Value should)/.test(message)) return message;
  const place = (Array.isArray(item?.loc) ? item.loc : []).slice(1);
  const name = [...place].reverse().find((x: unknown) => typeof x === "string" && x !== "value") ?? place.at(-1);
  const row = place.find((x: unknown) => typeof x === "number");
  if (name === undefined) return message;
  // The server's own words here are a search pattern, which tells a geneticist nothing.
  if (/^String should match pattern/.test(message)) return name === "condition_id"
    ? "The disease number is not written correctly. Examples: OMIM:149400, MONDO:0013827, ORPHA:3197"
    : `${enumText(name) ?? String(name).replaceAll("_", " ")}: ${errorText("This is not written in the expected form")}`;
  const label = enumText(name) ?? String(name).replaceAll("_", " ");
  return `${label}${typeof row === "number" ? ` (${row + 1})` : ""}: ${errorText(message)}`;
}

/** The reason in a refused response, whatever its form: a sentence, a list of field errors, or a coded object. */
export function refusalText(body: any, status: number): string {
  const detail = body?.detail;
  const parts: unknown[] = typeof detail === "string" ? [detail]
    : Array.isArray(detail) ? detail.map(fieldRefusal)
    : detail?.message ? [detail.message, ...(Array.isArray(detail.issues) ? detail.issues.map((item: any) => item?.message) : [])]
    : detail ? [JSON.stringify(detail)] : [];
  return parts.filter(Boolean).map(errorText).join(" · ") || (status >= 500 ? `${errorText("The server had a fault with this request. What was saved before is safe. Try again in a minute. If it stays so, tell your administrator")} (HTTP ${status})` : `HTTP ${status}`);
}
