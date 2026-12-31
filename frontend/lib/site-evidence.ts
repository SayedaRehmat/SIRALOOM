/**
 * Every figure of the public website stands here once, with the record it comes from (docs/validation/ in the repository).
 * Change a figure only together with its record. No figure without the words that limit it.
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

/** docs/validation/VALIDATION_PACKAGE.md section 3, run of 16 December 2026: how often the panel used the criterion that SIRALOOM proposed. */
export const CRITERIA: Array<[code: string, share: number]> = [
  ["PVS1", 100], ["PM4", 100], ["BA1", 98], ["PM2", 91], ["BP4", 86], ["PS1", 83], ["BS1", 79], ["PP3", 75], ["PM5", 56],
];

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

export const DEVELOPER_TEST: Text = [
  "Tests by the developer with public data, December 2026, with several versions of the program. They are not an independent study and not a clinical validation.",
  "اختبارات أجراها المطوّر ببيانات عامة في ديسمبر 2026 وبعدة إصدارات من البرنامج. وهي ليست دراسة مستقلة ولا تحققًا سريريًا.",
];
export const NOT_A_DEVICE: Text = [
  "SIRALOOM proposes and explains; a qualified person decides and signs. It is not an approved medical device. Each laboratory validates it with its own samples before any use for patients.",
  "يقترح SIRALOOM ويشرح، ويقرر شخص مؤهل ويوقّع. وهو ليس جهازًا طبيًا معتمدًا. ويتحقق منه كل مختبر بعيناته قبل أي استخدام للمرضى.",
];
export const NOT_COVERED: Text = [
  "Copy number changes, structural variants, repeat expansions, mitochondrial and tumor variants, and reading of FASTQ or BAM files.",
  "تغيّرات عدد النسخ والمتغيرات البنيوية وتوسعات التكرار ومتغيرات الميتوكوندريا والأورام، ومعالجة ملفات FASTQ أو BAM.",
];
