"use client";

import { SiteShell } from "../../../components/site-shell";
import { PilotBand } from "../../../components/site-parts";
import { useLanguage } from "../../../lib/i18n";

export default function Laboratories() {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  const rows: Array<[string, string, string, string]> = [
    ["Deployment", "النشر", "Installed on a laboratory server with Docker or Apptainer, or on Kubernetes. It can run without internet access once the reference data are installed.", "يُثبَّت على خادم المختبر باستخدام Docker أو Apptainer أو على Kubernetes. ويمكنه العمل دون إنترنت بعد تثبيت البيانات المرجعية."],
    ["Data", "البيانات", "Patient data, files and results stay on the laboratory's infrastructure. Backups and restores are part of the installation.", "تبقى بيانات المرضى والملفات والنتائج على بنية المختبر. النسخ الاحتياطي والاستعادة جزء من التثبيت."],
    ["Access", "الصلاحيات", "Local accounts or your identity provider. Roles for directors, geneticists, reviewers, scientists and bioinformaticians, with case-level access.", "حسابات محلية أو مزوّد الهوية لديك. أدوار للمديرين وأخصائيي الوراثة والمراجعين والعلماء وأخصائيي المعلوماتية الحيوية، مع صلاحيات على مستوى الحالة."],
    ["Policies", "السياسات", "Validated caller pipelines and the classification scope are laboratory policies, versioned and linked to your SOPs.", "خطوط الاستدعاء المعتمدة ونطاق التصنيف سياسات للمختبر، ذات نسخ ومرتبطة بإجراءات التشغيل لديك."],
    ["Traceability", "التتبع", "Every analysis records its inputs, tools, versions and resource releases. Every decision records its author and rationale.", "يسجّل كل تحليل مدخلاته وأدواته وإصداراته ونسخ موارده. ويسجّل كل قرار صاحبه ومبرره."],
    ["Validation", "التحقق", "A validation plan, reference data sets such as Genome in a Bottle and documented reference results give your laboratory's own validation a head start.", "خطة تحقق ومجموعات بيانات مرجعية مثل Genome in a Bottle ونتائج مرجعية موثقة تمنح تحقق مختبرك بداية متقدمة."],
  ];
  const questions: Array<[string, string, string, string]> = [
    ["Where are our patient data stored?", "أين تُحفظ بيانات مرضانا؟", "On your own servers. Patient data, results and reports stay inside your laboratory, and SIRALOOM has no access to your installation.", "على خوادمك. تبقى بيانات المرضى والنتائج والتقارير داخل مختبرك، ولا يملك SIRALOOM وصولًا إلى تثبيتك."],
    ["How accurate is it?", "ما مدى دقته؟", "SIRALOOM is measured against Genome in a Bottle, Ensembl, gnomAD, ClinVar, ClinGen expert panels and 100 published patients. The figures are on the Results page.", "يُقاس SIRALOOM مقابل Genome in a Bottle وEnsembl وgnomAD وClinVar ولجان خبراء ClinGen و100 مريض منشور. والأرقام في صفحة النتائج."],
    ["How do we validate it in our laboratory?", "كيف نتحقق منه في مختبرنا؟", "As with every new method: run known samples, compare, and have your director approve the result. We supply the validation plan, the reference results and support. SIRALOOM is laboratory software, not an approved medical device, and your laboratory signs every report.", "كما في كل طريقة جديدة: شغّلوا عينات معروفة وقارنوا، ثم يعتمد مديركم النتيجة. ونقدّم خطة التحقق والنتائج المرجعية والدعم. SIRALOOM برنامج مختبري وليس جهازًا طبيًا معتمدًا، ومختبركم يوقّع كل تقرير."],
    ["Can we see why a classification was proposed?", "هل يمكننا معرفة سبب اقتراح تصنيف؟", "Yes. Every criterion shows its evidence, its source and the release of that source. Reviewers can change it, and every change is recorded.", "نعم. يعرض كل معيار دليله ومصدره ونسخة المصدر. ويمكن للمراجعين تغييره، ويُسجَّل كل تغيير."],
    ["What happens when ClinVar changes?", "ماذا يحدث عندما يتغيّر ClinVar؟", "SIRALOOM compares the new release with your signed cases and shows which ones are affected. Signed reports are preserved, and a revision becomes a new version.", "يقارن SIRALOOM النسخة الجديدة بحالاتك الموقّعة ويعرض المتأثرة منها. وتُحفظ التقارير الموقّعة كما هي، ويصبح التعديل نسخة جديدة."],
    ["Do we keep access to our cases?", "هل نحتفظ بالوصول إلى حالاتنا؟", "Always. Cases, reports and history stay open and readable, even after a license ends. New analyses need a current license.", "دائمًا. تبقى الحالات والتقارير والسجل مفتوحة وقابلة للقراءة حتى بعد انتهاء الترخيص. وتحتاج التحاليل الجديدة إلى ترخيص سارٍ."],
    ["Which variants and assays are covered?", "ما المتغيرات والفحوص المشمولة؟", "Inherited single nucleotide variants and small indels from panels, exomes, genomes and families, starting from a VCF file. Other kinds of variants in the file are listed separately in the report.", "المتغيرات الوراثية المفردة والإدخالات والحذوفات الصغيرة من اللوحات والإكسوم والجينوم والعائلات، بدءًا من ملف VCF. وتُدرج الأنواع الأخرى الموجودة في الملف منفصلةً في التقرير."],
  ];
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">{L("Laboratories", "للمختبرات")}</p>
          <h1>{L("Your laboratory, your infrastructure, your decisions.", "مختبرك، بنيتك التحتية، قراراتك.")}</h1>
          <p className="lede">{L("SIRALOOM fits the way accredited laboratories work: validated methods, defined roles and records that stand up to audit.", "يتوافق SIRALOOM مع طريقة عمل المختبرات المعتمدة: منهجيات متحقق منها وأدوار محددة وسجلات تصمد أمام التدقيق.")}</p>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="list-rows">{rows.map(([en, ar, d, dar]) => <div key={en}><strong>{L(en, ar)}</strong><p className="body">{L(d, dar)}</p></div>)}</div>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="section-head"><h2>{L("Frequently asked questions", "الأسئلة الشائعة")}</h2></div>
          <div className="questions">{questions.map(([q, qar, a, aar]) => <details key={q}><summary>{L(q, qar)}</summary><p className="body">{L(a, aar)}</p></details>)}</div>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
