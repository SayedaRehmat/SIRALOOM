"use client";

import { useLanguage } from "../lib/i18n";

export function LanguageSwitcher({ className = "" }: { className?: string }) {
  const { language, setLanguage, t } = useLanguage();
  return (
    <div className={className ? `language-switcher ${className}` : "language-switcher"} role="group" aria-label={t("language.label")}>
      <button type="button" className={language === "en" ? "active" : ""} onClick={() => setLanguage("en")} aria-pressed={language === "en"}>English</button>
      <button type="button" className={language === "ar" ? "active" : ""} onClick={() => setLanguage("ar")} aria-pressed={language === "ar"}>العربية</button>
    </div>
  );
}
