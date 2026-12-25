"use client";

import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { messages, type TranslationKey } from "./messages";
import { enumLabel } from "./enum-labels";
import { serverText } from "./server-text";

export type AppLanguage = "en" | "ar";
export type AppDirection = "ltr" | "rtl";

const cookieKey = "siraloom.language";
const defaultLanguage: AppLanguage = "en";

function isAppLanguage(value: string | null): value is AppLanguage {
  return value === "en" || value === "ar";
}

function directionFor(language: AppLanguage): AppDirection {
  return language === "ar" ? "rtl" : "ltr";
}

function readInitialLanguage(initialLanguage?: AppLanguage): AppLanguage {
  if (initialLanguage) return initialLanguage;
  return defaultLanguage;
}

function persistLanguage(language: AppLanguage) {
  document.cookie = `${cookieKey}=${encodeURIComponent(language)}; Path=/; Max-Age=31536000; SameSite=Lax`;
}

export function getMessage(language: AppLanguage, key: TranslationKey): string {
  const english = messages.en[key] ?? key;
  if (language === "en") return english;
  return messages.ar[key] ?? english;
}

type LanguageContextValue = {
  language: AppLanguage;
  direction: AppDirection;
  setLanguage: (language: AppLanguage) => void;
  t: (key: TranslationKey) => string;
  label: (value: unknown) => string;
  /** A sentence written by the server, in the chosen language when a translation exists. */
  say: (value: unknown) => string;
};

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({
  children,
  initialLanguage,
}: {
  children: ReactNode;
  initialLanguage?: AppLanguage;
}) {
  const [language, setLanguageState] = useState<AppLanguage>(() =>
    readInitialLanguage(initialLanguage),
  );

  useEffect(() => {
    const direction = directionFor(language);
    document.documentElement.lang = language === "ar" ? "ar" : "en";
    document.documentElement.dir = direction;
    document.documentElement.dataset.language = language;
    document.documentElement.dataset.direction = direction;
    persistLanguage(language);
  }, [language]);

  const value = useMemo<LanguageContextValue>(
    () => ({
      language,
      direction: directionFor(language),
      setLanguage: setLanguageState,
      t: (key) => getMessage(language, key),
      label: (value) => enumLabel(language, value),
      say: (value) => serverText(language, value),
    }),
    [language],
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (!context) throw new Error("useLanguage must be used within LanguageProvider");
  return context;
}
