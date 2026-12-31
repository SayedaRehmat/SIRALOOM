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
    <div className="section-head"><h2>{L("What your laboratory can do with it.", "ما الذي يستطيع مختبرك فعله به.")}</h2>
      <p className="body">{L("Everything between the variant file and the signed report, in one program. All functions are in every plan.", "كل ما بين ملف المتغيرات والتقرير الموقّع، في برنامج واحد. وكل الوظائف متاحة في كل خطة.")}</p></div>
    <div className="abilities">{CAPABILITIES.map(({ title, text }) => <div key={title[0]}><h3>{T(title)}</h3><p className="body">{T(text)}</p></div>)}</div>
  </div></section>;
}

export function PilotBand() {
  const { L } = useText();
  return <section className="section section-last"><div className="sl-wrap"><div className="band">
    <div><h2>{L("See it with your own cases.", "جرّبه بحالاتك.")}</h2>
      <p className="band-body">{L("Install SIRALOOM on your server, run finished, de-identified cases and compare. The trial is free, and we answer your questions.",
        "ثبّت SIRALOOM على خادمك وشغّل حالات منتهية مجهولة الهوية وقارن النتائج. التجربة مجانية، ونجيب عن أسئلتك.")}</p></div>
    <Link className="btn btn-primary btn-lg" href="/contact">{L("Ask for a free pilot", "اطلب تجربة مجانية")}</Link>
  </div></div></section>;
}
