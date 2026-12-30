"use client";

import Link from "next/link";
import { SiteShell } from "../../../components/site-shell";
import { useLanguage } from "../../../lib/i18n";

const results = [
  ["5 of 6", "cases with the right gene first, and one second", "حالات كان الجين الصحيح فيها في المرتبة الأولى، وفي حالة واحدة في الثانية"],
  ["0 lost", "of 5.0 and 6.8 million variants in two genome files", "من 5.0 و6.8 مليون متغير في ملفي جينوم"],
  ["18 minutes", "until an exome is ready for review, with six cases running at once", "حتى يصبح الإكسوم جاهزًا للمراجعة، مع تشغيل ست حالات معًا"],
  ["2.5 hours", "until a whole genome is ready for review, alone on one server with 16 processors", "حتى يصبح الجينوم الكامل جاهزًا للمراجعة، وحده على خادم واحد به 16 معالجًا"],
];
const arabicValue: Record<string, string> = { "5 of 6": "5 من 6", "0 lost": "لم يُفقد أي متغير", "18 minutes": "18 دقيقة", "2.5 hours": "ساعتان ونصف" };
const files = [
  ["/media/siraloom-results.pdf", "All results (PDF)", "كل النتائج (PDF، بالإنجليزية)"],
  ["/media/siraloom-report-family-genome.pdf", "Signed report of the family genome (PDF)", "التقرير الموقّع لجينوم العائلة (PDF، بالإنجليزية)"],
  ["/media/siraloom-report-reanalysis.pdf", "Revised report after new ClinVar data (PDF)", "التقرير المعدّل بعد بيانات ClinVar الجديدة (PDF، بالإنجليزية)"],
  ["/media/siraloom-report-arabic.pdf", "Report in Arabic (PDF)", "تقرير بالعربية (PDF)"],
];

export default function Demo() {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  return (
    <SiteShell showLanguageSwitcher>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">SIRALOOM Germline</p>
          <h1>{L("A family genome, from the VCF file to the signed report. Video, under two minutes.", "جينوم عائلة، من ملف VCF إلى التقرير الموقّع. فيديو في أقل من دقيقتين.")}</h1>
          <p className="lede">{L("Public genomes of Genome in a Bottle, called with DRAGEN. The variants and findings of a published patient were placed into them. The video has no sound.",
            "جينومات عامة من Genome in a Bottle، استُدعيت متغيراتها ببرنامج DRAGEN، ووُضعت فيها متغيرات مريض منشور وعلاماته. الفيديو بلا صوت، ونصوصه بالإنجليزية.")}</p>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <video controls playsInline preload="none" poster="/media/siraloom-demo.jpg" style={{ width: "100%", height: "auto", aspectRatio: "16 / 9", borderRadius: 8 }}
            aria-label={L("Demonstration video of SIRALOOM Germline", "فيديو توضيحي لبرنامج SIRALOOM Germline")}>
            <source src="/media/siraloom-demo.mp4" type="video/mp4" />
          </video>
          <h2 className="h2" style={{ marginTop: 40 }}>{L("Results in numbers", "النتائج بالأرقام")}</h2>
          <dl style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 16, margin: "20px 0 0" }}>
            {results.map(([value, en, ar]) => <div key={value} style={{ borderTop: "2px solid #94605A", paddingTop: 12 }}>
              <dt style={{ fontSize: 26, fontWeight: 600, color: "#94605A" }}>{L(value, arabicValue[value] ?? value)}</dt><dd className="body" style={{ margin: "6px 0 0" }}>{L(en, ar)}</dd></div>)}
          </dl>
          <p className="body" style={{ marginTop: 18 }}>{L("Tests by the developer with public data, December 2026; not an independent study.", "اختبارات أجراها المطوّر ببيانات عامة في ديسمبر 2026، وليست دراسة مستقلة.")}</p>
          <ul className="body" style={{ marginTop: 12, paddingInlineStart: 20 }}>
            {files.map(([href, en, ar]) => <li key={href}><a href={href} target="_blank" rel="noopener" style={{ color: "#94605A", textDecoration: "underline" }}>{L(en, ar)}</a></li>)}
          </ul>
          <p className="body" style={{ marginTop: 18 }}>{L("SIRALOOM proposes and explains; a qualified person decides and signs. It is not an approved medical device.",
            "يقترح SIRALOOM ويشرح، ويقرر شخص مؤهل ويوقّع. وهو ليس جهازًا طبيًا معتمدًا.")}</p>
          <div className="hero-actions" style={{ justifyContent: "flex-start" }}><Link className="btn btn-primary btn-lg" href="/contact">{L("Ask for a free pilot", "اطلب تجربة مجانية")}</Link></div>
        </div></section>
      </main>
    </SiteShell>
  );
}
