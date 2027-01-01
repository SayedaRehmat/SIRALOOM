/**
 * Every figure of the public website stands here once, with the record it comes from (docs/validation/ in the repository).
 * Change a figure only together with its record. The scope and who measured stand beside the figures; the complete limits are in the validation package and the license agreement.
 */
export type Text = [en: string, ar: string];

/** The four figures of the first page. */
export const HEADLINE: Array<{ value: Text; text: Text }> = [
  { value: ["11.8 million", "11.8 مليون"], text: ["variants in two whole-genome files carried through the analysis, and none lost", "متغير في ملفي جينوم كامل مرّت عبر التحليل دون فقدان أي منها"] },
  { value: ["117 of 117", "117 من 117"], text: ["disease-causing variants found in 100 published patients", "متغيرًا مسببًا للمرض عُثر عليها لدى 100 مريض منشور"] },
  { value: ["900 of 900", "900 من 900"], text: ["gene, effect and protein annotations identical to Ensembl", "توصيف للجين والتأثير والبروتين مطابق لـ Ensembl"] },
  { value: ["18 minutes", "18 دقيقة"], text: ["to an exome ready for review, with six cases running at once", "حتى يصبح الإكسوم جاهزًا للمراجعة، مع ست حالات معًا"] },
];

/** SIRALOOM against the published source. docs/validation/FINAL_CHECK.md section 6 and public/media/siraloom-results.pdf */
export const AGAINST_SOURCES: Array<{ what: Text; source: string; result: Text }> = [
  { what: ["Whole genome HG002 (DRAGEN), all variants", "جينوم HG002 الكامل (DRAGEN)، كل متغيرات الملف"], source: "Source VCF, GIAB", result: ["5,007,541 of 5,007,541 identical", "5,007,541 من 5,007,541 متطابقة"] },
  { what: ["Family genome (DRAGEN), all variants", "جينوم عائلة (DRAGEN)، كل متغيرات الملف"], source: "Source VCF, GIAB trio", result: ["6,800,026 of 6,800,026 identical", "6,800,026 من 6,800,026 متطابقة"] },
  { what: ["Family genome genotypes, after five forced interruptions", "الأنماط الجينية لجينوم عائلة، بعد خمسة أعطال متعمدة"], source: "NIST benchmark", result: ["3,717,216 of 3,717,216 identical", "3,717,216 من 3,717,216 متطابقة"] },
  { what: ["Gene, effect and protein change", "الجين والتأثير والتغيّر البروتيني"], source: "Ensembl", result: ["900 of 900 identical", "900 من 900 متطابقة"] },
  { what: ["Population frequency", "التكرار السكاني"], source: "gnomAD 4.1", result: ["120 of 120 identical", "120 من 120 متطابقة"] },
  { what: ["Pathogenic stop, frameshift, splice and missense variants brought to review without using ClinVar's classification", "أنواع معروفة من المتغيرات المسببة للمرض (توقف، إزاحة الإطار، موقع التضفير، مغلّطة) عُرضت للمراجعة دون استخدام تصنيف ClinVar"], source: "ClinVar", result: ["2,061 of 2,061 found", "2,061 من 2,061 عُرضت"] },
];

/** docs/validation/FIRST_CUSTOMER_RUN_2026-12-26.md. No figures about the order of the genes: they were measured with the list
 *  that was replaced by Exomiser's own order on 1 January 2027 (FAILURE_MODES N418). */
export const PATIENTS: Array<{ value: Text; text: Text }> = [
  { value: ["117 of 117", "117 من 117"], text: ["disease-causing variants found", "متغيرًا مسببًا للمرض عُثر عليها"] },
  { value: ["117 of 117", "117 من 117"], text: ["with the published zygosity", "بنفس حالة الزيجوت المنشورة"] },
  { value: ["100 of 100", "100 من 100"], text: ["cases taken to a signed report", "حالة وصلت إلى تقرير موقّع"] },
];

/** docs/validation/VALIDATION_PACKAGE.md section 3, run of 16 December 2026: how often the panel used the criterion that SIRALOOM proposed.
 *  Four examples; the page says so and offers the complete table (PM5 is the lowest with 56 %). */
export const CRITERIA: Array<[code: string, share: number]> = [["PVS1", 100], ["PM4", 100], ["BA1", 98], ["PM2", 91]];

/** public/media/siraloom-results.pdf: one server with 16 processors. */
export const TIMES: Array<{ value: Text; text: Text }> = [
  { value: ["18 min", "18 دقيقة"], text: ["to an exome ready for review, with six cases running at once", "حتى يصبح الإكسوم جاهزًا للمراجعة، مع ست حالات معًا"] },
  { value: ["2.5 h", "ساعتان ونصف"], text: ["to a whole genome ready for review", "حتى يصبح الجينوم الكامل جاهزًا للمراجعة، وحده"] },
  { value: ["2 min", "دقيقتان"], text: ["or less to automatic recovery after a forced stop", "كحد أقصى، حتى استؤنف العمل تلقائيًا بعد إيقاف برنامج بالقوة"] },
];

export const FILES: Array<{ href: string; text: Text }> = [
  { href: "/media/siraloom-results.pdf", text: ["All results on two pages (PDF)", "كل النتائج في صفحتين (PDF، بالإنجليزية)"] },
  { href: "/media/siraloom-report-family-genome.pdf", text: ["Signed report of the family genome (PDF)", "التقرير الموقّع لجينوم العائلة (PDF، بالإنجليزية)"] },
  { href: "/media/siraloom-report-reanalysis.pdf", text: ["Revised report after new ClinVar data (PDF)", "التقرير المعدّل بعد بيانات ClinVar الجديدة (PDF، بالإنجليزية)"] },
  { href: "/media/siraloom-report-arabic.pdf", text: ["Report in Arabic (PDF)", "تقرير بالعربية (PDF)"] },
];

/** Says who measured and with what. It stays beside the figures: without it they would promise more than was measured. */
export const HOW_MEASURED: Text = [
  "Measured by SIRALOOM in December 2026 with public reference data.",
  "قاسه فريق SIRALOOM في ديسمبر 2026 ببيانات مرجعية عامة.",
];
/** Programs, databases and standards that SIRALOOM reads, runs or speaks. Names only: no partnership is claimed. */
export const WORKS_WITH = ["DRAGEN", "GATK", "DeepVariant", "Ensembl VEP", "gnomAD", "ClinVar", "ClinGen", "HPO", "Exomiser", "PanelApp", "HL7", "FHIR"];

export const CAPABILITIES: Array<{ title: Text; text: Text }> = [
  { title: ["Panels, exomes, genomes, trios", "لوحات وإكسوم وجينوم وعائلات"], text: ["One workflow for inherited SNVs and small indels, in GRCh38 or GRCh37.", "سير عمل واحد للمتغيرات الوراثية المفردة والإدخالات والحذوفات الصغيرة، بإصدار GRCh38 أو GRCh37."] },
  { title: ["Phenotype-driven ranking", "ترتيب حسب النمط الظاهري"], text: ["Exomiser compares the patient's HPO terms with every gene. ClinVar, family and inheritance stand beside its ranking.", "يقارن Exomiser مصطلحات HPO للمريض بكل جين، وتظهر معلومات ClinVar والعائلة ونمط الوراثة بجانب ترتيبه."] },
  { title: ["ACMG/AMP with ClinGen rules", "ACMG/AMP مع قواعد ClinGen"], text: ["Criteria proposed with their evidence, strength and points, and expert panel rules for their genes.", "معايير مقترحة مع أدلتها وقوتها ونقاطها، وقواعد لجان الخبراء لجيناتها."] },
  { title: ["Family analysis", "تحليل العائلة"], text: ["De novo, inherited and compound heterozygous variants, resolved from the parents' genotypes.", "المتغيرات الجديدة والموروثة والمتغاير المركّب، محددة من الأنماط الجينية للوالدين."] },
  { title: ["Evidence in one place", "الأدلة في مكان واحد"], text: ["Population, clinical, predictor and literature evidence on one page, next to your own licensed sources.", "أدلة السكان والأدلة السريرية والمتنبئات والأدبيات في صفحة واحدة، إلى جانب مصادرك المرخّصة."] },
  { title: ["Quality control", "ضبط الجودة"], text: ["Your acceptance limits, with sex, relationship and sample identity checks before interpretation.", "حدود القبول لديك، مع فحص الجنس والقرابة وهوية العينة قبل التفسير."] },
  { title: ["Signed reports", "تقارير موقّعة"], text: ["Versioned PDF reports in English and Arabic, with a second reviewer where your policy requires one.", "تقارير PDF ذات نسخ بالإنجليزية والعربية، مع مراجع ثانٍ حيث تشترط سياستك ذلك."] },
  { title: ["Continuous reanalysis", "إعادة تحليل مستمرة"], text: ["Every new ClinVar release is compared with your signed cases, so new knowledge reaches past patients.", "تُقارن كل نسخة جديدة من ClinVar بحالاتك الموقّعة، فتصل المعرفة الجديدة إلى المرضى السابقين."] },
  { title: ["LIMS integration", "التكامل مع نظام المختبر"], text: ["Orders arrive and results return through HL7 or FHIR.", "تصل الطلبات وتعود النتائج عبر HL7 أو FHIR."] },
];

export const ROLES: Array<{ title: Text; text: Text }> = [
  { title: ["Laboratory directors", "مديرو المختبرات"], text: ["Turnaround, open work and sign-out at a glance, and policies that apply to every case.", "زمن الإنجاز والعمل المفتوح والاعتماد بنظرة واحدة، وسياسات تسري على كل حالة."] },
  { title: ["Clinical geneticists", "أخصائيو الوراثة"], text: ["Ranked genes, complete evidence and editable criteria, with a draft interpretation to start from.", "جينات مرتّبة وأدلة كاملة ومعايير قابلة للتعديل، مع مسودة تفسير للبدء منها."] },
  { title: ["Bioinformaticians", "أخصائيو المعلوماتية الحيوية"], text: ["Resumable analyses, versioned reference data and the exact provenance of every result.", "تحليلات قابلة للاستئناف وبيانات مرجعية ذات نسخ والمصدر الدقيق لكل نتيجة."] },
  { title: ["IT and quality teams", "فرق التقنية والجودة"], text: ["Deployment on your own servers, single sign-on, backups and a tamper-evident audit trail.", "نشر على خوادمك ودخول موحد ونسخ احتياطي وسجل تدقيق يكشف العبث."] },
];

/** docs/validation/SECURITY_PRIVACY_EVIDENCE.md: every line has an automated test named there. */
export const SECURITY: Array<{ title: Text; points: Text[] }> = [
  { title: ["Your data, your infrastructure", "بياناتك وبنيتك التحتية"], points: [
    ["Patient data, files, results and reports stay on the laboratory's servers.", "تبقى بيانات المرضى والملفات والنتائج والتقارير على خوادم المختبر."],
    ["Lookups in public scientific sources carry variant or gene identifiers, never patient identifiers.", "لا تحمل الاستعلامات في المصادر العلمية العامة سوى معرّفات المتغير أو الجين، وليس معرّفات المريض أبدًا."],
    ["Analysis runs offline once the reference data are installed.", "يعمل التحليل دون اتصال بعد تثبيت البيانات المرجعية."]] },
  { title: ["Access control", "التحكم في الوصول"], points: [
    ["Single sign-on through OIDC (Entra ID, Okta, Keycloak), or local accounts with a second sign-in step.", "دخول موحد عبر OIDC (Entra ID وOkta وKeycloak)، أو حسابات محلية مع خطوة دخول ثانية."],
    ["Permissions by role, and access lists for single cases.", "صلاحيات حسب الدور، وقوائم وصول للحالات الفردية."],
    ["Sign-out only by authorized roles, with an independent second reviewer when your policy requires one.", "الاعتماد للأدوار المخوّلة فقط، مع مراجع ثانٍ مستقل عندما تشترط سياستك ذلك."]] },
  { title: ["Integrity and audit", "السلامة والتدقيق"], points: [
    ["An append-only audit trail, hash-chained so that tampering becomes visible.", "سجل تدقيق يُضاف إليه فقط، مترابط بالبصمات بحيث يظهر أي عبث."],
    ["Files, reference data and reports are stored with SHA-256 checksums and verified on download.", "تُحفظ الملفات والبيانات المرجعية والتقارير مع بصمات SHA-256 وتُفحص عند التنزيل."],
    ["Signed reports are immutable. A correction creates a new version linked to the earlier one.", "التقارير الموقّعة لا تتغيّر. وينشئ التصحيح نسخة جديدة مرتبطة بالسابقة."]] },
  { title: ["Operations", "التشغيل"], points: [
    ["HTTPS by default, with the database and queue closed to the outside.", "اتصال HTTPS افتراضيًا، مع إغلاق قاعدة البيانات وقائمة الانتظار أمام الخارج."],
    ["Consistent backups and restores with one command.", "نسخ احتياطي واستعادة متسقة بأمر واحد."],
    ["Analyses continue from the last completed step after a restart.", "تستمر التحليلات من آخر خطوة مكتملة بعد إعادة التشغيل."]] },
];
