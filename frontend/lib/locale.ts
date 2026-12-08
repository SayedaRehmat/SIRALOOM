/** Locale for dates and numbers in the interface: English (day-month-year) or Arabic with Latin digits. */
export function uiLocale(): string {
  if (typeof document === "undefined") return "en-GB";
  return document.documentElement.lang === "ar" ? "ar-u-nu-latn" : "en-GB";
}
