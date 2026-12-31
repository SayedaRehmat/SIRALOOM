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
    ["Validation", "التحقق", "SIRALOOM supports your validation with reference data sets such as GIAB. Clinical use follows the laboratory's own validation and sign-out.", "يدعم SIRALOOM تحقق مختبرك بمجموعات بيانات مرجعية مثل GIAB. ويخضع الاستخدام السريري لتحقق المختبر واعتماده."],
  ];
  const questions: Array<[string, string, string, string]> = [
    ["Where is our patient data?", "أين توجد بيانات مرضانا؟", "On your server. SIRALOOM has no cloud service that receives it, and we have no access to your installation.", "على خادمك. لا توجد لدى SIRALOOM خدمة سحابية تستقبلها، ولا نستطيع الوصول إلى تثبيتك."],
    ["What was it tested against, and may we see the failures?", "بماذا قورن في الاختبار، وهل يمكننا رؤية الإخفاقات؟", "Against Genome in a Bottle, Ensembl, gnomAD, ClinVar, ClinGen experts and published patients. The page Evidence shows the results, also the weak ones.", "بـ Genome in a Bottle وEnsembl وgnomAD وClinVar وخبراء ClinGen ومرضى منشورين. وتعرض صفحة الأدلة النتائج، بما فيها الضعيفة."],
    ["Is it certified?", "هل هو معتمد؟", "No. SIRALOOM is not an approved medical device, and no laboratory has validated it with its own patients yet. Your laboratory validates it and signs every report.", "لا. SIRALOOM ليس جهازًا طبيًا معتمدًا، ولم يتحقق منه أي مختبر بمرضاه بعد. يتحقق منه مختبرك ويوقّع كل تقرير."],
    ["Can we see why a class was proposed?", "هل يمكننا معرفة سبب اقتراح تصنيف؟", "Yes. Every criterion shows its reason, its source and the release of the source. A person can change it, and the change is recorded.", "نعم. يعرض كل معيار سببه ومصدره ونسخة المصدر. ويمكن لشخص تغييره، ويُسجَّل التغيير."],
    ["What happens when ClinVar changes next year?", "ماذا يحدث عندما يتغيّر ClinVar العام القادم؟", "SIRALOOM compares the new release with your finished cases and shows which ones changed. The signed report stays as it was until you sign a new one.", "يقارن SIRALOOM النسخة الجديدة بحالاتك المنتهية ويعرض ما تغيّر. ويبقى التقرير الموقّع كما هو حتى توقّع تقريرًا جديدًا."],
    ["What happens to our cases when the license ends?", "ماذا يحدث لحالاتنا عند انتهاء الترخيص؟", "They stay open and readable, with their reports and history. Only new analyses need a license.", "تبقى مفتوحة وقابلة للقراءة مع تقاريرها وسجلها. التحاليل الجديدة فقط تحتاج إلى ترخيص."],
    ["What does it not do?", "ما الذي لا يفعله؟", "It does not call variants from raw reads, and it does not interpret copy number, structural, repeat expansion, mitochondrial or tumor variants.", "لا يستدعي المتغيرات من القراءات الخام، ولا يفسّر تغيّرات عدد النسخ أو المتغيرات البنيوية أو توسعات التكرار أو متغيرات الميتوكوندريا أو الأورام."],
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
        <section className="section"><div className="sl-wrap">
          <div className="section-head"><h2>{L("Questions to ask every supplier.", "أسئلة تُطرح على كل مورّد.")}</h2><p className="body">{L("Ask them of SIRALOOM and of every other product you look at. These are our answers.", "اطرحها على SIRALOOM وعلى كل منتج آخر تدرسه. وهذه إجاباتنا.")}</p></div>
          <div className="questions">{questions.map(([q, qar, a, aar]) => <details key={q}><summary>{L(q, qar)}</summary><p className="body">{L(a, aar)}</p></details>)}</div>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
