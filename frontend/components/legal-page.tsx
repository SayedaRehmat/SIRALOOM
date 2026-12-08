"use client";

import type { ReactNode } from "react";
import { SiteShell } from "./site-shell";
import { useLanguage } from "../lib/i18n";

export type Bilingual = { en: ReactNode; ar: ReactNode };
export type LegalSection = { heading: Bilingual; body: Bilingual[] };

/** Legal document layout shared by Terms, Privacy and Refund pages (English and Arabic). */
export function LegalPage({ title, effective, sections, footer }: { title: Bilingual; effective: Bilingual; sections: LegalSection[]; footer?: Bilingual }) {
  const { language } = useLanguage();
  const pick = (value: Bilingual) => (language === "ar" ? value.ar : value.en);
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">{language === "ar" ? "قانوني" : "Legal"}</p>
          <h1>{pick(title)}</h1>
          <p className="lede">{pick(effective)}</p>
        </div></section>
        <section className="section legal-doc"><div className="sl-wrap">
          {sections.map((section, index) => (
            <article key={index}>
              <h2>{pick(section.heading)}</h2>
              {section.body.map((paragraph, i) => <div className="body" key={i}>{pick(paragraph)}</div>)}
            </article>
          ))}
          {footer && <p className="legal-foot">{pick(footer)}</p>}
        </div></section>
      </main>
    </SiteShell>
  );
}
