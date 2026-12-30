"use client";

import Link from "next/link";
import { SiteShell } from "../../components/site-shell";
import { WovenWordmark } from "../../components/brand";
import { useLanguage } from "../../lib/i18n";

export default function Home() {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  const steps: Array<[string, string]> = [
    ["VCF intake", "استقبال VCF"], ["Annotation", "التوصيف"], ["Population", "التكرار السكاني"], ["Evidence", "الأدلة"],
    ["ACMG/AMP", "ACMG/AMP"], ["Review", "المراجعة"], ["Report", "التقرير"], ["Reanalysis", "إعادة التحليل"],
  ];
  const rows: Array<[string, string, string, string, string]> = [
    ["SCN1A", "c.2836C>T p.(Arg946Cys)", "p", L("Pathogenic", "ممرض"), L("de novo", "مستجد")],
    ["KCNQ2", "c.881C>T p.(Ala294Val)", "lp", L("Likely pathogenic", "مرجح الإمراض"), L("de novo", "مستجد")],
    ["CDKL5", "c.215T>C p.(Ile72Thr)", "v", L("Uncertain significance", "غير محدد الأهمية"), L("X-linked", "مرتبط بـ X")],
    ["PCDH19", "c.1019A>G p.(Asn340Ser)", "lb", L("Likely benign", "مرجح الحميدية"), L("maternal", "من الأم")],
  ];
  const methods: Array<[string, string, string]> = [
    ["Ensembl VEP", "Consequences on MANE transcripts", "العواقب على نصوص MANE"],
    ["gnomAD", "Population frequency, allele number", "التكرار السكاني وعدد الأليلات"],
    ["ClinVar · ClinGen", "Assertions, dosage, gene–disease", "التأكيدات والجرعة وعلاقة الجين بالمرض"],
    ["ACMG/AMP 2015", "Criteria with ClinGen SVI points", "المعايير مع نقاط ClinGen SVI"],
    ["HPO · Exomiser", "Phenotype-driven prioritization", "الترتيب حسب النمط الظاهري"],
  ];
  return (
    <SiteShell showLanguageSwitcher>
      <main>
        <section className="hero">
          <div className="sl-wrap">
            <p className="kicker">{L("The genomic laboratory platform", "منصة المختبر الجينومي")}</p>
            <WovenWordmark width={980} height={150} />
            <h1>{L("Every thread of genomic work, woven into one record.", "كل خيوط العمل الجينومي، منسوجة في سجل واحد.")}</h1>
            <p className="lede">{L(
              "SIRALOOM brings sequencing results, reference data, evidence and expert decisions into one platform that your laboratory installs, runs and controls.",
              "يجمع SIRALOOM نتائج التسلسل والبيانات المرجعية والأدلة وقرارات الخبراء في منصة واحدة يثبّتها مختبرك ويشغّلها ويتحكم بها."
            )}</p>
            <div className="hero-actions">
              <Link className="btn btn-primary btn-lg" href="/contact">{L("Request a demo", "اطلب عرضاً")}</Link>
              <Link className="btn btn-quiet btn-lg" href="/demo">{L("Watch the video", "شاهد الفيديو")}</Link>
              <Link className="btn btn-quiet btn-lg" href="/services/variant">{L("SIRALOOM Germline", "SIRALOOM Germline")}</Link>
            </div>
          </div>
        </section>

        <section className="section">
          <div className="sl-wrap">
            <div className="section-head">
              <div><p className="kicker">{L("One platform", "منصة واحدة")}</p><h2 style={{ marginTop: 14 }}>{L("The case stays whole, from intake to reanalysis.", "تبقى الحالة كاملة، من الاستقبال حتى إعادة التحليل.")}</h2></div>
              <p className="body">{L(
                "Genomic laboratories run their work across pipelines, spreadsheets, databases and documents. SIRALOOM joins them around the case, so every result, decision and report can be traced back to its source.",
                "تُدار أعمال المختبرات الجينومية عبر خطوط معالجة وجداول وقواعد بيانات ومستندات متفرقة. يجمعها SIRALOOM حول الحالة، فيمكن تتبع كل نتيجة وقرار وتقرير إلى مصدره."
              )}</p>
            </div>
            <div className="grid-3">
              <div><span className="num">01</span><h3>{L("One record per case", "سجل واحد لكل حالة")}</h3><p className="body" style={{ marginTop: 10 }}>{L("Specimens, files, analyses, evidence, decisions and signed reports stay connected.", "تبقى العينات والملفات والتحليلات والأدلة والقرارات والتقارير الموقّعة مترابطة.")}</p></div>
              <div><span className="num">02</span><h3>{L("Evidence with provenance", "أدلة موثقة المصدر")}</h3><p className="body" style={{ marginTop: 10 }}>{L("Each result records the tool, version and source release that produced it.", "تسجّل كل نتيجة الأداة والإصدار ونسخة المصدر التي أنتجتها.")}</p></div>
              <div><span className="num">03</span><h3>{L("Under your governance", "تحت حوكمة مختبرك")}</h3><p className="body" style={{ marginTop: 10 }}>{L("Installed on your infrastructure, with roles, SOP-backed policies and a complete audit trail.", "تثبيت على بنيتك التحتية، مع أدوار وسياسات مستندة إلى إجراءات التشغيل وسجل تدقيق كامل.")}</p></div>
            </div>
          </div>
        </section>

        <section className="section">
          <div className="sl-wrap">
            <div className="section-head">
              <div><p className="kicker">{L("First application", "التطبيق الأول")}</p><h2 style={{ marginTop: 14 }}>SIRALOOM Germline</h2></div>
              <p className="body">{L(
                "Interpretation of germline SNVs and indels — from the VCF your pipeline produces to a signed report, and back again when evidence changes.",
                "تفسير المتغيرات الوراثية الصغيرة (SNV وindel) — من ملف VCF الذي ينتجه خط المعالجة لديك حتى التقرير الموقّع، والعودة إليه عند تغيّر الأدلة."
              )}</p>
            </div>
            <div className="steps">{steps.map(([en, ar]) => <div key={en}>{L(en, ar)}</div>)}</div>
            <div className="panel-preview" aria-label={L("Interface preview", "معاينة الواجهة")}>
              <div className="bar"><span>GV-2026-0184 · {L("Proband · trio", "المريض الأساسي · ثلاثي")}</span><span className="tag">{L("In review", "قيد المراجعة")}</span></div>
              <table>
                <thead><tr><th>{L("Gene", "الجين")}</th><th>HGVS</th><th>{L("Classification", "التصنيف")}</th><th>{L("Inheritance", "الوراثة")}</th></tr></thead>
                <tbody>{rows.map(([g, h, c, label, inh]) => <tr key={g}><td><strong>{g}</strong></td><td className="mono" dir="ltr">{h}</td><td><span className={`cls ${c}`}>{label}</span></td><td>{inh}</td></tr>)}</tbody>
              </table>
              <div className="foot"><span>ACMG/AMP · ClinGen SVI · VEP 116 · gnomAD v4.1</span><span>{L("Illustrative data", "بيانات توضيحية")}</span></div>
            </div>
          </div>
        </section>

        <section className="section">
          <div className="sl-wrap">
            <div className="section-head">
              <div><p className="kicker">{L("Established methods", "منهجيات راسخة")}</p><h2 style={{ marginTop: 14 }}>{L("Built on the standards laboratories already use.", "مبني على المعايير التي تستخدمها المختبرات.")}</h2></div>
              <p className="body">{L("SIRALOOM runs recognized tools and reference releases, records their versions, and applies published interpretation guidelines.", "يشغّل SIRALOOM أدوات ومراجع معتمدة، ويسجّل إصداراتها، ويطبّق إرشادات التفسير المنشورة.")}</p>
            </div>
            <div className="methods">{methods.map(([n, en, ar]) => <div key={n}><strong dir="ltr">{n}</strong><span>{L(en, ar)}</span></div>)}</div>
          </div>
        </section>

        <section className="section">
          <div className="sl-wrap">
            <div className="facts">
              <div className="fact"><strong>{L("Runs in your laboratory", "يعمل داخل مختبرك")}</strong><span>{L("Installed on your own servers. Patient data stays on your infrastructure.", "يُثبَّت على خوادمك. تبقى بيانات المرضى على بنيتك التحتية.")}</span></div>
              <div className="fact"><strong>{L("Caller-aware intake", "استقبال يراعي أداة الاستدعاء")}</strong><span>{L("VCFs from DRAGEN, GATK and DeepVariant, validated against your reference.", "ملفات VCF من DRAGEN وGATK وDeepVariant، يتم التحقق منها مقابل المرجع لديك.")}</span></div>
              <div className="fact"><strong>{L("Exome, genome and trio", "إكسوم وجينوم وثلاثي")}</strong><span>{L("Singleton and family analyses with inheritance and segregation evidence.", "تحليلات فردية وعائلية مع أدلة الوراثة والانعزال.")}</span></div>
              <div className="fact"><strong>{L("English and Arabic", "الإنجليزية والعربية")}</strong><span>{L("The full interface in both languages, including right-to-left layout.", "الواجهة كاملة باللغتين، بما في ذلك الاتجاه من اليمين إلى اليسار.")}</span></div>
            </div>
          </div>
        </section>

        <section className="section" style={{ borderTop: 0, paddingTop: 24 }}>
          <div className="sl-wrap">
            <div className="band">
              <h2>{L("See SIRALOOM with your own data.", "شاهد SIRALOOM ببياناتك.")}</h2>
              <Link className="btn btn-primary btn-lg" href="/contact">{L("Request a demo", "اطلب عرضاً")}</Link>
            </div>
          </div>
        </section>
      </main>
    </SiteShell>
  );
}
