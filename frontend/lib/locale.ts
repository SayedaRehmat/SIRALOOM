/** Locale for dates and numbers: in English year-month-day and 24 hours (05/12 is another day in London than in New York), or Arabic with Latin digits. */
export function uiLocale(): string {
  return typeof document !== "undefined" && document.documentElement.lang === "ar" ? "ar-u-nu-latn" : "en-CA-u-hc-h23";
}
