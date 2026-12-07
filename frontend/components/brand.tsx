"use client";

import Link from "next/link";
import { useLanguage } from "../lib/i18n";

/** The SIRALOOM mark: separate threads (tools, data, evidence) are carried along one
 *  path — the journey, drawn as an S — and woven into a single visible piece. */
export function BrandMark({ size = 32, tone = "light" }: { size?: number; tone?: "light" | "dark" }) {
  const ink = tone === "dark" ? "#F3ECF8" : "var(--sl-ink)";
  return (
    <svg viewBox="0 0 48 48" width={size} height={size} fill="none" strokeLinecap="round" aria-hidden="true" focusable="false">
      <path d="M10 27 H38 C42.5 27 42.5 33 38 33 H10 C5.5 33 5.5 39 10 39 H38" stroke="var(--sl-lilac-400)" strokeWidth="3" />
      <path d="M4 6 C4 14 14 14 14 21 V30.6 M14 35.4 V45 M13 2 C13 10 19 14 19 21 V24.6 M19 29.4 V36.6 M19 41.4 V45 M24 8 C24 16 24 14 24 21 V30.6 M24 35.4 V45 M35 3 C35 11 29 14 29 21 V24.6 M29 29.4 V36.6 M29 41.4 V45 M44 7 C44 15 34 14 34 21 V30.6 M34 35.4 V45" stroke={ink} strokeWidth="2.2" />
      <circle cx="4" cy="6" r="1.8" fill="var(--sl-sage-500)" />
    </svg>
  );
}

export function Brand({ tagline = true, tone = "light" }: { tagline?: boolean; tone?: "light" | "dark" }) {
  const { t } = useLanguage();
  return (
    <Link href="/" className={`brand brand-${tone}`} aria-label="SIRALOOM">
      <BrandMark size={34} tone={tone} />
      <span className="brand-text">
        <span className="brand-name">SIRALOOM</span>
        {tagline && <span className="brand-tagline">{t("public.brand.tagline")}</span>}
      </span>
    </Link>
  );
}
