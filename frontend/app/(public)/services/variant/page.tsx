"use client";

import Link from "next/link";
import { SiteShell } from "../../../../components/site-shell";
import { useLanguage } from "../../../../lib/i18n";

export default function Germline() {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  const stages: Array<[string, string, string, string]> = [
    ["VCF intake", "استقبال VCF", "Structural, reference and caller checks for DRAGEN, GATK and DeepVariant files; validated pipelines approved once by the laboratory.", "فحوص البنية والمرجع وأداة الاستدعاء لملفات DRAGEN وGATK وDeepVariant؛ خطوط المعالجة المعتمدة يقرّها المختبر مرة واحدة."],
    ["Normalisation", "التطبيع", "Left-alignment and multi-allelic decomposition with bcftools against the selected reference build.", "المحاذاة اليسرى وتفكيك الأليلات المتعددة باستخدام bcftools مقابل إصدار المرجع المختار."],
    ["Annotation", "التوصيف", "Ensembl VEP run offline, with MANE Select transcript choice and HGVS nomenclature.", "تشغيل Ensembl VEP دون اتصال، مع اختيار نص MANE Select وتسمية HGVS."],
    ["Population frequency", "التكرار السكاني", "gnomAD frequencies by genetic ancestry group, with allele number so absence at a called site is distinguished from no coverage.", "تكرارات gnomAD حسب مجموعة الأصل الجيني، مع عدد الأليلات لتمييز الغياب في موقع مُستدعى عن انعدام التغطية."],
    ["Evidence", "الأدلة", "ClinVar, ClinGen dosage and gene–disease validity, PanelApp, predictors and literature, each with its source release.", "ClinVar وجرعة ClinGen وصلاحية علاقة الجين بالمرض وPanelApp والمتنبئات والأدبيات، كلٌّ مع نسخة مصدره."],
    ["Classification", "التصنيف", "ACMG/AMP 2015 criteria with ClinGen SVI recommendations and Bayesian points; ClinGen VCEP specifications where approved.", "معايير ACMG/AMP 2015 مع توصيات ClinGen SVI والنقاط البايزية؛ ومواصفات ClinGen VCEP حيث تُعتمد."],
    ["Prioritisation", "الترتيب", "Inheritance-aware filters, gene panels, HPO phenotypes and Exomiser ranking order the variants for review.", "مرشحات حسب نمط الوراثة ولوحات الجينات والأنماط الظاهرية HPO وترتيب Exomiser لتنظيم المتغيرات للمراجعة."],
    ["Review and sign-out", "المراجعة والاعتماد", "Criterion-level review, confirmation, reportability and a second reviewer, recorded with rationale.", "مراجعة على مستوى المعيار والتأكيد وقابلية الإبلاغ ومراجع ثانٍ، مع تسجيل المبررات."],
    ["Report", "التقرير", "Versioned, signed reports with methods, limitations and resource versions.", "تقارير موقّعة ذات نسخ تتضمن المنهجية والقيود وإصدارات الموارد."],
    ["Reanalysis", "إعادة التحليل", "New resource releases or clinical information flag affected cases; reanalysis creates a new, traceable version.", "إصدارات الموارد الجديدة أو المعلومات السريرية تُنبّه للحالات المتأثرة؛ وتنشئ إعادة التحليل نسخة جديدة قابلة للتتبع."],
  ];
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">SIRALOOM Germline</p>
          <h1>{L("Germline SNV and indel interpretation, from VCF to signed report.", "تفسير المتغيرات الوراثية الصغيرة، من VCF حتى التقرير الموقّع.")}</h1>
          <p className="lede">{L("For exome, genome and trio analyses in clinical and research genetics laboratories.", "لتحليلات الإكسوم والجينوم والثلاثي في مختبرات الوراثة السريرية والبحثية.")}</p>
          <div className="hero-actions" style={{ justifyContent: "flex-start" }}><Link className="btn btn-primary btn-lg" href="/contact">{L("Request a demo", "اطلب عرضاً")}</Link><Link className="btn btn-quiet btn-lg" href="/demo">{L("Watch the video", "شاهد الفيديو")}</Link></div>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="list-rows">{stages.map(([en, ar, d, dar], i) => <div key={en}><strong><span style={{ color: "var(--sl-lilac-600)", marginInlineEnd: 12 }}>{String(i + 1).padStart(2, "0")}</span>{L(en, ar)}</strong><p className="body">{L(d, dar)}</p></div>)}</div>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="facts">
            <div className="fact"><strong>{L("Inputs", "المدخلات")}</strong><span>{L("VCF, VCF.GZ, BGZF with TBI or CSI index. GRCh38 and GRCh37.", "VCF وVCF.GZ وBGZF مع فهرس TBI أو CSI. GRCh38 وGRCh37.")}</span></div>
            <div className="fact"><strong>{L("Scale", "الحجم")}</strong><span>{L("Analyses run in partitions on your servers; several cases run at once.", "تعمل التحليلات على أجزاء في خوادمك؛ وتعمل عدة حالات في الوقت نفسه.")}</span></div>
            <div className="fact"><strong>{L("Your resources", "مواردك")}</strong><span>{L("Licensed sources such as SpliceAI or HGMD are installed under the laboratory's own license.", "تُثبَّت المصادر المرخّصة مثل SpliceAI أو HGMD بترخيص المختبر نفسه.")}</span></div>
            <div className="fact"><strong>{L("Exports", "التصدير")}</strong><span>{L("Signed PDF reports, complete variant tables and the full case history.", "تقارير PDF موقّعة وجداول المتغيرات الكاملة وسجل الحالة الكامل.")}</span></div>
          </div>
        </div></section>
      </main>
    </SiteShell>
  );
}
