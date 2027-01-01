"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useLanguage } from "../lib/i18n";
import { CAPABILITIES, type Text } from "../lib/site-evidence";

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

export function Capabilities() {
  const { L, T } = useText();
  return <section className="section"><div className="sl-wrap">
    <div className="section-head"><h2>{L("Everything between the variant file and the signed report.", "كل ما بين ملف المتغيرات والتقرير الموقّع.")}</h2>
      <p className="body">{L("One platform in place of separate pipelines, databases, spreadsheets and report templates.", "منصة واحدة بدلًا من خطوط معالجة وقواعد بيانات وجداول وقوالب تقارير منفصلة.")}</p></div>
    <div className="abilities">{CAPABILITIES.map(({ title, text }) => <div key={title[0]}><h3>{T(title)}</h3><p className="body">{T(text)}</p></div>)}</div>
  </div></section>;
}

export function PilotBand() {
  const { L } = useText();
  return <section className="section section-last"><div className="sl-wrap"><div className="band">
    <div><h2>{L("See SIRALOOM on your own cases.", "شاهد SIRALOOM على حالاتك.")}</h2>
      <p className="band-body">{L("Run a free pilot on your infrastructure with de-identified cases, and compare the results with your current method.",
        "أجرِ تجربة مجانية على بنيتك التحتية بحالات مجهولة الهوية، وقارن النتائج بطريقتك الحالية.")}</p></div>
    <Link className="btn btn-primary btn-lg" href="/contact">{L("Request a pilot", "اطلب تجربة")}</Link>
  </div></div></section>;
}
