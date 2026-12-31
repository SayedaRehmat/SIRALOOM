"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useLanguage } from "../lib/i18n";
import type { Text } from "../lib/site-evidence";

export function useText() {
  const { language } = useLanguage();
  const arabic = language === "ar";
  return { arabic, L: (en: string, ar: string) => (arabic ? ar : en), T: (text: Text) => text[arabic ? 1 : 0] };
}

/** A real screen of SIRALOOM. The caption says what it is and that the patient is not real. */
export function Screen({ name, width, height, alt, caption, eager }: { name: string; width: number; height: number; alt: string; caption?: ReactNode; eager?: boolean }) {
  return <figure className="screen">
    <div className="screen-frame" dir="ltr"><img src={`/media/site/${name}.webp`} width={width} height={height} alt={alt} loading={eager ? "eager" : "lazy"} /></div>
    {caption && <figcaption>{caption}</figcaption>}
  </figure>;
}

export function PilotBand() {
  const { L } = useText();
  return <section className="section section-last"><div className="sl-wrap"><div className="band">
    <div><h2>{L("Compare it with your own method.", "قارنه بطريقتك الحالية.")}</h2>
      <p className="band-body">{L("Pilot laboratories run finished, de-identified cases in SIRALOOM and compare each result with what they already know. The trial is free.",
        "تشغّل المختبرات التجريبية حالات منتهية مجهولة الهوية في SIRALOOM وتقارن كل نتيجة بما تعرفه مسبقًا. التجربة مجانية.")}</p></div>
    <Link className="btn btn-primary btn-lg" href="/contact">{L("Ask for a free pilot", "اطلب تجربة مجانية")}</Link>
  </div></div></section>;
}
