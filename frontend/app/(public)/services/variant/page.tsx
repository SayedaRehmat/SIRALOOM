"use client";

import Link from "next/link";
import { SiteShell } from "../../../../components/site-shell";
import { PilotBand, Screen } from "../../../../components/site-parts";
import { useLanguage } from "../../../../lib/i18n";

export default function Germline() {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  const stages: Array<[string, string, string, string]> = [
    ["VCF intake", "استقبال VCF", "Structural, reference and caller checks for DRAGEN, GATK and DeepVariant files; validated pipelines approved once by the laboratory.", "فحوص البنية والمرجع وأداة الاستدعاء لملفات DRAGEN وGATK وDeepVariant؛ خطوط المعالجة المعتمدة يقرّها المختبر مرة واحدة."],
    ["Normalization", "التطبيع", "Left-alignment and multi-allelic decomposition with bcftools against the selected reference build.", "المحاذاة اليسرى وتفكيك الأليلات المتعددة باستخدام bcftools مقابل إصدار المرجع المختار."],
    ["Annotation", "التوصيف", "Ensembl VEP run offline, with MANE Select transcript choice and HGVS nomenclature.", "تشغيل Ensembl VEP دون اتصال، مع اختيار نص MANE Select وتسمية HGVS."],
    ["Population frequency", "التكرار السكاني", "gnomAD frequencies by genetic ancestry group, with allele numbers that separate true absence from missing coverage.", "تكرارات gnomAD حسب مجموعة الأصل الجيني، مع عدد الأليلات لتمييز الغياب في موقع مُستدعى عن انعدام التغطية."],
    ["Evidence", "الأدلة", "ClinVar, ClinGen dosage and gene–disease validity, PanelApp, predictors and literature, each with its source release.", "ClinVar وجرعة ClinGen وصلاحية علاقة الجين بالمرض وPanelApp والمتنبئات والأدبيات، كلٌّ مع نسخة مصدره."],
    ["Classification", "التصنيف", "ACMG/AMP 2015 criteria with ClinGen SVI recommendations and Bayesian points; ClinGen VCEP specifications where approved.", "معايير ACMG/AMP 2015 مع توصيات ClinGen SVI والنقاط البايزية؛ ومواصفات ClinGen VCEP حيث تُعتمد."],
    ["Prioritization", "الترتيب", "Inheritance-aware filters, gene panels, HPO phenotypes and Exomiser ranking order the variants for review.", "مرشحات حسب نمط الوراثة ولوحات الجينات والأنماط الظاهرية HPO وترتيب Exomiser لتنظيم المتغيرات للمراجعة."],
    ["Review and sign-out", "المراجعة والاعتماد", "Criterion-level review, confirmation, reportability and a second reviewer, recorded with rationale.", "مراجعة على مستوى المعيار والتأكيد وقابلية الإبلاغ ومراجع ثانٍ، مع تسجيل المبررات."],
    ["Report", "التقرير", "Versioned, signed reports with interpretation, methods and resource versions.", "تقارير موقّعة ذات نسخ تتضمن التفسير والمنهجية وإصدارات الموارد."],
    ["Reanalysis", "إعادة التحليل", "New resource releases or clinical information flag affected cases; reanalysis creates a new, traceable version.", "إصدارات الموارد الجديدة أو المعلومات السريرية تُنبّه للحالات المتأثرة؛ وتنشئ إعادة التحليل نسخة جديدة قابلة للتتبع."],
  ];
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">SIRALOOM Germline</p>
          <h1>{L("Germline variant interpretation, from VCF to signed report.", "تفسير المتغيرات الوراثية الصغيرة، من VCF حتى التقرير الموقّع.")}</h1>
          <p className="lede">{L("Inherited SNVs and small indels from panels, exomes, genomes and trios, for clinical and research genetics laboratories.", "المتغيرات الوراثية المفردة والإدخالات والحذوفات الصغيرة من اللوحات والإكسوم والجينوم والعائلات، لمختبرات الوراثة السريرية والبحثية.")}</p>
          <div className="hero-actions" style={{ justifyContent: "flex-start" }}><Link className="btn btn-primary btn-lg" href="/contact">{L("Request a pilot", "اطلب تجربة")}</Link><Link className="btn btn-quiet btn-lg" href="/evidence">{L("See the results", "شاهد النتائج")}</Link><Link className="btn btn-quiet btn-lg" href="/demo">{L("Watch the video", "شاهد الفيديو")}</Link></div>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="list-rows">{stages.map(([en, ar, d, dar], i) => <div key={en}><strong><span style={{ color: "var(--sl-lilac-600)", marginInlineEnd: 12 }}>{String(i + 1).padStart(2, "0")}</span>{L(en, ar)}</strong><p className="body">{L(d, dar)}</p></div>)}</div>
        </div></section>
        <section className="section"><div className="sl-wrap show">
          <article><div><h2>{L("Trios, resolved.", "تحليل العائلة كاملة.")}</h2><p className="body">{L("Parental origin, de novo and compound heterozygous variants are worked out from the family's genotypes and shown beside each variant.",
            "يُحدَّد الأصل الأبوي والمتغيرات الجديدة والمتغاير المركّب من الأنماط الجينية للعائلة وتُعرض بجانب كل متغير.")}</p></div>
            <Screen name="family" width={380} height={300} alt={L("Family tree of an ill child and healthy parents, all three sequenced", "شجرة عائلة لطفل مريض ووالدين سليمين، وقد فُحص الثلاثة")} /></article>
          <article><div><h2>{L("Reports ready for the clinician.", "تقارير جاهزة للطبيب.")}</h2><p className="body">{L("Findings, interpretation, methods, database releases and signature in one document. Each revision names the report it replaces and why.",
            "النتائج والتفسير والطرق ونسخ قواعد البيانات والتوقيع. وعند تعديله يذكر التقرير الجديد التقرير الذي يحل محله والسبب.")}</p>
            <p className="body"><a className="text-link" href="/media/siraloom-report-family-genome.pdf" target="_blank" rel="noopener">{L("Open this report (PDF)", "افتح هذا التقرير (PDF، بالإنجليزية)")}</a><br /><a className="text-link" href="/media/siraloom-report-arabic.pdf" target="_blank" rel="noopener">{L("Open a report in Arabic (PDF)", "افتح تقريرًا بالعربية (PDF)")}</a></p></div>
            <Screen name="report" width={910} height={1287} alt={L("First page of a signed report of a demonstration patient", "الصفحة الأولى من تقرير موقّع لمريض توضيحي")} /></article>
          <article><div><h2>{L("Native in English and Arabic.", "بالعربية والإنجليزية على حد سواء.")}</h2><p className="body">{L("The workspace, the manual and the signed report, with full right-to-left layout.", "مساحة العمل والدليل والتقرير الموقّع، بتخطيط كامل من اليمين إلى اليسار.")}</p></div>
            <Screen name="arabic" width={1120} height={610} alt={L("The laboratory overview in Arabic", "النظرة العامة للمختبر بالعربية")} /></article>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="facts">
            <div className="fact"><strong>{L("Inputs", "المدخلات")}</strong><span>{L("VCF, VCF.GZ, BGZF with TBI or CSI index. GRCh38 and GRCh37.", "VCF وVCF.GZ وBGZF مع فهرس TBI أو CSI. GRCh38 وGRCh37.")}</span></div>
            <div className="fact"><strong>{L("Scale", "الحجم")}</strong><span>{L("Parallel processing on your servers, from a single panel to several genomes at once.", "معالجة متوازية على خوادمك، من لوحة واحدة إلى عدة جينومات معًا.")}</span></div>
            <div className="fact"><strong>{L("Your resources", "مواردك")}</strong><span>{L("Connects your licensed sources, such as SpliceAI, OMIM or HGMD.", "يربط مصادرك المرخّصة مثل SpliceAI وOMIM وHGMD.")}</span></div>
            <div className="fact"><strong>{L("Exports", "التصدير")}</strong><span>{L("Signed PDF reports, complete variant tables and the full case history.", "تقارير PDF موقّعة وجداول المتغيرات الكاملة وسجل الحالة الكامل.")}</span></div>
          </div>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
