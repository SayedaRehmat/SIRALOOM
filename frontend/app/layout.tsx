import type { Metadata } from "next";
import { cookies } from "next/headers";
import type { ReactNode } from "react";
import "@fontsource-variable/inter";
import "@fontsource-variable/archivo/wdth.css";
import "@fontsource/ibm-plex-sans-arabic/400.css";
import "@fontsource/ibm-plex-sans-arabic/500.css";
import "@fontsource/ibm-plex-sans-arabic/600.css";
import "./tokens.css";
import "./globals.css";
import "./public-theme.css";
import "../components/lab-shell.css";
import "../components/public-polish.css";
import "./siraloom.css";
import "./site.css";
import { LanguageProvider, type AppLanguage } from "../lib/i18n";

export const metadata: Metadata = {
  title: "SIRALOOM",
  description: "SIRALOOM — one platform for genomic laboratory work, from VCF to report.",
};

function cookieLanguage(value: string | undefined): AppLanguage {
  return value === "ar" ? "ar" : "en";
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  const cookieStore = await cookies();
  const language = cookieLanguage(cookieStore.get("siraloom.language")?.value);
  const direction = language === "ar" ? "rtl" : "ltr";

  return (
    <html lang={language === "ar" ? "ar" : "en"} dir={direction}>
      <body>
        <LanguageProvider initialLanguage={language}>{children}</LanguageProvider>
      </body>
    </html>
  );
}
