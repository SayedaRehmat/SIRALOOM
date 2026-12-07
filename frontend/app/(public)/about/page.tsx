"use client";

import Link from "next/link";
import { SiteShell } from "../../../components/site-shell";
import { useLanguage } from "../../../lib/i18n";

export default function Laboratories() {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  const rows: Array<[string, string, string, string]> = [
    ["Deployment", "النشر", "Installed on a laboratory server with Docker Compose, or on Kubernetes. Runs without internet access once resources are installed.", "يُثبَّت على خادم المختبر باستخدام Docker Compose أو على Kubernetes. يعمل دون اتصال بالإنترنت بعد تثبيت الموارد."],
    ["Data", "البيانات", "Patient data, files and results stay on the laboratory's infrastructure. Backups and restores are part of the installation.", "تبقى بيانات المرضى والملفات والنتائج على بنية المختبر. النسخ الاحتياطي والاستعادة جزء من التثبيت."],
    ["Access", "الصلاحيات", "Local accounts or your identity provider. Roles for directors, geneticists, reviewers, scientists and bioinformaticians, with case-level access.", "حسابات محلية أو مزوّد الهوية لديك. أدوار للمديرين وأخصائيي الوراثة والمراجعين والعلماء وأخصائيي المعلوماتية الحيوية، مع صلاحيات على مستوى الحالة."],
    ["Policies", "السياسات", "Validated caller pipelines and the classification scope are laboratory policies, versioned and linked to your SOPs.", "خطوط الاستدعاء المعتمدة ونطاق التصنيف سياسات للمختبر، ذات نسخ ومرتبطة بإجراءات التشغيل لديك."],
    ["Traceability", "التتبع", "Every analysis records its inputs, tools, versions and resource releases. Every decision records its author and rationale.", "يسجّل كل تحليل مدخلاته وأدواته وإصداراته ونسخ موارده. ويسجّل كل قرار صاحبه ومبرره."],
    ["Validation", "التحقق", "SIRALOOM supports your validation with reference data sets such as GIAB. Clinical use follows the laboratory's own validation and sign-out.", "يدعم SIRALOOM تحقق مختبرك بمجموعات بيانات مرجعية مثل GIAB. ويخضع الاستخدام السريري لتحقق المختبر واعتماده."],
  ];
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">{L("Laboratories", "للمختبرات")}</p>
          <h1>{L("Your laboratory, your infrastructure, your decisions.", "مختبرك، بنيتك التحتية، قراراتك.")}</h1>
          <p className="lede">{L("SIRALOOM is installed and operated by the laboratory. It fits the way accredited laboratories work: validated methods, defined roles and records that stand up to audit.", "يُثبّت المختبر SIRALOOM ويشغّله. ويتوافق مع طريقة عمل المختبرات المعتمدة: منهجيات متحقق منها وأدوار محددة وسجلات تصمد أمام التدقيق.")}</p>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="list-rows">{rows.map(([en, ar, d, dar]) => <div key={en}><strong>{L(en, ar)}</strong><p className="body">{L(d, dar)}</p></div>)}</div>
        </div></section>
        <section className="section" style={{ borderTop: 0, paddingTop: 24 }}><div className="sl-wrap">
          <div className="band"><h2>{L("Plan an installation.", "خطط للتثبيت.")}</h2><Link className="btn btn-primary btn-lg" href="/contact">{L("Contact us", "تواصل معنا")}</Link></div>
        </div></section>
      </main>
    </SiteShell>
  );
}
