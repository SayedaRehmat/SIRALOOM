"use client";

import Link from "next/link";
import { SiteShell } from "../../../components/site-shell";
import { PilotBand } from "../../../components/site-parts";
import { useLanguage } from "../../../lib/i18n";

export default function Platform() {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  const layers: Array<[string, string, string, string]> = [
    ["Case record", "سجل الحالة", "Patient context, specimens, files, analyses and reports, versioned and linked.", "سياق المريض والعينات والملفات والتحليلات والتقارير، بنسخ مترابطة."],
    ["Workflow engine", "محرك سير العمل", "Durable, resumable analyses that run on your servers and survive restarts.", "تحليلات متينة قابلة للاستئناف تعمل على خوادمك وتستمر بعد إعادة التشغيل."],
    ["Resource registry", "سجل الموارد", "Reference genomes, annotation caches and databases — staged, checksummed, qualified and approved before use.", "الجينومات المرجعية وذاكرات التوصيف وقواعد البيانات — تُجهَّز ويُتحقق منها وتُؤهَّل وتُعتمد قبل الاستخدام."],
    ["Evidence and decisions", "الأدلة والقرارات", "Computed evidence, reviewer decisions and sign-out recorded with who, when and why.", "الأدلة المحسوبة وقرارات المراجعين والاعتماد مسجّلة مع من ومتى ولماذا."],
    ["Governance", "الحوكمة", "Roles, case-level access, laboratory policies backed by SOPs, and a complete audit trail.", "أدوار وصلاحيات على مستوى الحالة وسياسات مختبر مستندة إلى إجراءات التشغيل وسجل تدقيق كامل."],
  ];
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">{L("Platform", "المنصة")}</p>
          <h1>{L("One foundation for the genomic laboratory.", "أساس واحد للمختبر الجينومي.")}</h1>
          <p className="lede">{L("SIRALOOM is a platform first. Each application — beginning with SIRALOOM Germline — uses the same case record, workflow engine, resources and governance.", "SIRALOOM منصة أولاً. يستخدم كل تطبيق — بدءاً بـ SIRALOOM Germline — نفس سجل الحالة ومحرك سير العمل والموارد والحوكمة.")}</p>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="stack" aria-hidden="true">
            <div className="stack-app">SIRALOOM Germline<small>{L("Inherited SNVs and small indels", "المتغيرات الوراثية الصغيرة")}</small></div>
            <div className="stack-layers">{layers.map(([en, ar]) => <span key={en}>{L(en, ar)}</span>)}</div>
            <div className="stack-base">{L("Your server: Docker, Kubernetes or Apptainer", "خادمك: Docker أو Kubernetes أو Apptainer")}</div>
          </div>
          <div className="list-rows">{layers.map(([en, ar, d, dar]) => <div key={en}><strong>{L(en, ar)}</strong><p className="body">{L(d, dar)}</p></div>)}</div>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="section-head">
            <div><p className="kicker">{L("Applications", "التطبيقات")}</p><h2 style={{ marginTop: 14 }}>SIRALOOM Germline</h2></div>
            <div><p className="body">{L("Germline SNV and indel interpretation from VCF to signed report and reanalysis. Available now.", "تفسير المتغيرات الوراثية الصغيرة من VCF حتى التقرير الموقّع وإعادة التحليل. متاح الآن.")}</p>
              <Link className="btn btn-quiet" href="/services/variant" style={{ marginTop: 20 }}>{L("Explore Germline", "استكشف Germline")}</Link></div>
          </div>
          <p className="body">{L("Germline is the only application today. Copy number changes, structural variants, mitochondrial and tumor variants are not covered.", "Germline هو التطبيق الوحيد اليوم. ولا تشمل المنصة تغيّرات عدد النسخ والمتغيرات البنيوية ومتغيرات الميتوكوندريا والأورام.")}</p>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
