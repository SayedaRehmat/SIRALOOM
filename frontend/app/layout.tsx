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
  metadataBase: new URL("https://siraloom.vercel.app"),
  title: "SIRALOOM",
  description: "The platform for genomic laboratories. Germline SNV and indel interpretation from VCF to signed report, on your own server.",
  openGraph: { siteName: "SIRALOOM", type: "website", images: [{ url: "/media/site/share.jpg", width: 1200, height: 630 }] },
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
