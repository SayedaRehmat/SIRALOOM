/**
 * Every figure of the public website stands here once, with the record it comes from (docs/validation/ in the repository).
 * Change a figure only together with its record. The scope and who measured stand beside the figures; the complete limits are in the validation package and the license agreement.
 */
export type Text = [en: string, ar: string];

/** The four figures of the first page. */
export const HEADLINE: Array<{ value: Text; text: Text }> = [
  { value: ["0 lost", "لم يُفقد شيء"], text: ["of 11.8 million variants in two whole-genome files, compared one by one", "من 11.8 مليون متغير في ملفي جينوم كامل، قورنت واحدًا واحدًا"] },
  { value: ["117 of 117", "117 من 117"], text: ["disease-causing variants of 100 published patients found", "متغيرًا مسببًا للمرض لدى 100 مريض منشور عُثر عليها"] },
  { value: ["900 of 900", "900 من 900"], text: ["genes, effects and protein changes the same as Ensembl", "جين وتأثير وتغيّر بروتيني مطابقة لـ Ensembl"] },
  { value: ["0", "0"], text: ["disease-causing variants called benign, among 13,233 classified by ClinGen experts", "متغيرات مسببة للمرض صُنّفت حميدة، من بين 13,233 متغيرًا صنّفها خبراء ClinGen"] },
];

/** SIRALOOM against the published source. docs/validation/FINAL_CHECK.md section 6 and public/media/siraloom-results.pdf */
export const AGAINST_SOURCES: Array<{ what: Text; source: string; result: Text }> = [
  { what: ["Whole genome HG002 (DRAGEN), every variant of the file", "جينوم HG002 الكامل (DRAGEN)، كل متغيرات الملف"], source: "Input file, GIAB sample", result: ["5,007,541 of 5,007,541 the same", "5,007,541 من 5,007,541 متطابقة"] },
  { what: ["Family genome (DRAGEN), every variant of the file", "جينوم عائلة (DRAGEN)، كل متغيرات الملف"], source: "Input file, GIAB samples", result: ["6,800,026 of 6,800,026 the same", "6,800,026 من 6,800,026 متطابقة"] },
  { what: ["Genotypes of a family genome, after five interruptions made on purpose", "الأنماط الجينية لجينوم عائلة، بعد خمسة أعطال متعمدة"], source: "NIST benchmark", result: ["3,717,216 of 3,717,216 the same", "3,717,216 من 3,717,216 متطابقة"] },
  { what: ["Gene, effect and protein change", "الجين والتأثير والتغيّر البروتيني"], source: "Ensembl", result: ["900 of 900 the same", "900 من 900 متطابقة"] },
  { what: ["Population frequency", "التكرار السكاني"], source: "gnomAD 4.1", result: ["120 of 120 the same", "120 من 120 متطابقة"] },
  { what: ["Well-known kinds of disease-causing variants (stop, frameshift, splice site, missense) shown for review without using ClinVar's class", "أنواع معروفة من المتغيرات المسببة للمرض (توقف، إزاحة الإطار، موقع التضفير، مغلّطة) عُرضت للمراجعة دون استخدام تصنيف ClinVar"], source: "ClinVar", result: ["2,061 of 2,061 shown", "2,061 من 2,061 عُرضت"] },
];

/** docs/validation/FIRST_CUSTOMER_RUN_2026-12-26.md: the first run, before the ranking was corrected with these patients in view. */
export const PATIENTS: Array<{ value: string; text: Text }> = [
  { value: "61", text: ["right gene in first place", "الجين الصحيح في المرتبة الأولى"] },
  { value: "80", text: ["right gene among the first 5", "الجين الصحيح ضمن أول 5"] },
  { value: "87", text: ["right gene among the first 20", "الجين الصحيح ضمن أول 20"] },
];

/** docs/validation/VALIDATION_PACKAGE.md section 3, run of 16 December 2026: how often the panel used the criterion that SIRALOOM proposed.
 *  Four examples; the page says so and offers the complete table (PM5 is the lowest with 56 %). */
export const CRITERIA: Array<[code: string, share: number]> = [["PVS1", 100], ["PM4", 100], ["BA1", 98], ["PM2", 91]];

/** public/media/siraloom-results.pdf: one server with 16 processors. */
export const TIMES: Array<{ value: Text; text: Text }> = [
  { value: ["18 min", "18 دقيقة"], text: ["until an exome is ready for review, six cases running at once", "حتى يصبح الإكسوم جاهزًا للمراجعة، مع ست حالات معًا"] },
  { value: ["2.5 h", "ساعتان ونصف"], text: ["until a whole genome is ready for review, running alone", "حتى يصبح الجينوم الكامل جاهزًا للمراجعة، وحده"] },
  { value: ["2 min", "دقيقتان"], text: ["at the most, until work went on by itself after a program was stopped by force", "كحد أقصى، حتى استؤنف العمل تلقائيًا بعد إيقاف برنامج بالقوة"] },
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
export const SCOPE: Text = [
  "Inherited single nucleotide variants and small indels, from panels, exomes, genomes and families. Other kinds of variants in the file are listed separately in the report.",
  "المتغيرات الوراثية المفردة والإدخالات والحذوفات الصغيرة، من اللوحات والإكسوم والجينوم والعائلات. وتُدرج الأنواع الأخرى الموجودة في الملف منفصلةً في التقرير.",
];

export const CAPABILITIES: Array<{ title: Text; text: Text }> = [
  { title: ["Panels, exomes, genomes, families", "لوحات وإكسوم وجينوم وعائلات"], text: ["VCF files from DRAGEN, GATK, DeepVariant and other callers, in GRCh38 or GRCh37.", "ملفات VCF من DRAGEN وGATK وDeepVariant وغيرها، بإصدار GRCh38 أو GRCh37."] },
  { title: ["The likely gene first", "الجين الأرجح أولًا"], text: ["Genes ranked by the patient's findings (HPO, Exomiser), the kind of variant, inheritance and family.", "ترتيب الجينات حسب علامات المريض (HPO وExomiser) ونوع المتغير والوراثة والعائلة."] },
  { title: ["ACMG/AMP with ClinGen rules", "ACMG/AMP مع قواعد ClinGen"], text: ["Criteria proposed with reason, source and points, and the rules of ClinGen expert panels for their genes.", "معايير مقترحة مع السبب والمصدر والنقاط، وقواعد لجان خبراء ClinGen لجيناتها."] },
  { title: ["Where the variant came from", "من أين جاء المتغير"], text: ["From the mother, from the father, one from each, or new in the child.", "من الأم أو من الأب أو واحد من كل منهما، أو جديد لدى الطفل."] },
  { title: ["All sources on one page", "كل المصادر في صفحة واحدة"], text: ["gnomAD, ClinVar, ClinGen, REVEL, AlphaMissense and literature, and your own licensed sources.", "gnomAD وClinVar وClinGen وREVEL وAlphaMissense والأدبيات، ومصادرك المرخّصة."] },
  { title: ["Quality before interpretation", "الجودة قبل التفسير"], text: ["Your own limits, a sex check, a family check, and a check for the same person in another case.", "حدودك الخاصة وفحص الجنس وفحص العائلة وفحص وجود الشخص نفسه في حالة أخرى."] },
  { title: ["Signed reports in two languages", "تقارير موقّعة بلغتين"], text: ["PDF in English or Arabic, with a second person where your laboratory requires one.", "ملف PDF بالإنجليزية أو العربية، مع شخص ثانٍ إذا اشترط مختبرك ذلك."] },
  { title: ["Reanalysis that comes to you", "إعادة تحليل تصل إليك"], text: ["New ClinVar data are compared with your finished cases, and you see which ones changed.", "تُقارن بيانات ClinVar الجديدة بحالاتك المنتهية، وترى ما الذي تغيّر."] },
  { title: ["Connected to your LIMS", "متصل بنظام المختبر"], text: ["Orders come in and results go out by HL7 or FHIR.", "تصل الطلبات وتُرسل النتائج عبر HL7 أو FHIR."] },
  { title: ["Ready for an audit", "جاهز للتدقيق"], text: ["Every step, version and decision is recorded, and the complete case can be exported.", "كل خطوة وإصدار وقرار مسجّل، ويمكن تصدير الحالة كاملة."] },
  { title: ["On your own servers", "على خوادمك"], text: ["Docker, Kubernetes or Apptainer. Patient data stay with you.", "Docker أو Kubernetes أو Apptainer. وتبقى بيانات المرضى لديك."] },
  { title: ["Goes on after a failure", "يستمر بعد العطل"], text: ["After a power cut or a restart, an analysis continues where it stopped.", "بعد انقطاع الكهرباء أو إعادة التشغيل يستمر التحليل من حيث توقف."] },
];
