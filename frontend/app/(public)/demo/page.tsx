"use client";

import Link from "next/link";
import { SiteShell } from "../../../components/site-shell";
import { useLanguage } from "../../../lib/i18n";

export default function Demo() {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  return (
    <SiteShell showLanguageSwitcher>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">SIRALOOM Germline</p>
          <h1>{L("See the way from a VCF file to a signed report. Video, under two minutes.", "شاهد الطريق من ملف VCF إلى تقرير موقّع. فيديو في أقل من دقيقتين.")}</h1>
          <p className="lede">{L("One case with an invented patient: the family, the quality, the evidence, the ACMG criteria and the report. The video has no sound.",
            "حالة واحدة لمريض افتراضي: العائلة والجودة والأدلة ومعايير ACMG والتقرير. الفيديو بلا صوت، ونصوصه بالإنجليزية.")}</p>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <video controls playsInline preload="none" poster="/media/siraloom-demo.jpg" style={{ width: "100%", height: "auto", aspectRatio: "16 / 9", borderRadius: 8 }}
            aria-label={L("Demonstration video of SIRALOOM Germline", "فيديو توضيحي لبرنامج SIRALOOM Germline")}>
            <source src="/media/siraloom-demo.mp4" type="video/mp4" />
          </video>
          <p className="body" style={{ marginTop: 18 }}>{L("SIRALOOM proposes and explains; a qualified person decides and signs. It is not an approved medical device.",
            "يقترح SIRALOOM ويشرح، ويقرر شخص مؤهل ويوقّع. وهو ليس جهازًا طبيًا معتمدًا.")}</p>
          <div className="hero-actions" style={{ justifyContent: "flex-start" }}><Link className="btn btn-primary btn-lg" href="/contact">{L("Ask for a free pilot", "اطلب تجربة مجانية")}</Link></div>
        </div></section>
      </main>
    </SiteShell>
  );
}
