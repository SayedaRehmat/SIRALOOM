// Display labels for backend codes (statuses, states, roles, classifications).
// English is derived from the code; Arabic comes from this table.
import type { AppLanguage } from "./i18n";

export const ENUM_AR: Record<string, string> = {
  // Lifecycle
  CREATED: "تم الإنشاء", QUEUED: "في قائمة الانتظار", QUEUING: "قيد الجدولة", RUNNING: "قيد التشغيل", STARTED: "بدأ",
  SUCCEEDED: "نجح", SUCCESS: "نجح", FAILED: "فشل", FAIL: "فشل", PASS: "اجتاز", WARN: "تحذير", PASS_WITH_WARNINGS: "اجتاز مع تحذيرات",
  CANCELLED: "أُلغي", CANCEL_REQUESTED: "طُلب الإلغاء", BLOCKED: "محظور", PENDING: "معلّق", COMPLETED: "مكتمل", COMPLETE: "مكتمل",
  IN_PROGRESS: "قيد التنفيذ", NOT_STARTED: "لم يبدأ", RETRYING: "إعادة المحاولة", RETRY: "إعادة المحاولة",
  RETRYABLE_FAILURE: "فشل قابل لإعادة المحاولة", TERMINAL_FAILURE: "فشل نهائي", RESOURCE_FAILURE: "فشل المورد",
  INTERRUPTED: "متوقف", RECOVERY_REQUIRED: "يتطلب الاستعادة", DISPATCH_FAILED: "فشل الإرسال", PREFLIGHT_FAILED: "فشل الفحص المسبق",
  REQUIRES_REVIEW: "يتطلب مراجعة", REVIEW_REQUIRED: "يتطلب مراجعة", NEEDS_REVIEW: "يحتاج مراجعة", HUMAN_REVIEW: "مراجعة بشرية",
  HUMAN_REVIEW_REQUIRED: "تتطلب مراجعة بشرية", REQUIRE_HUMAN_REVIEW: "تتطلب مراجعة بشرية", IN_REVIEW: "قيد المراجعة",
  APPROVED: "معتمد", REJECTED: "مرفوض", ACCEPTED: "مقبول", DECLINED: "مرفوض", WAIVED: "مُعفى", DEFERRED: "مؤجل",
  DRAFT: "مسودة", FINAL: "نهائي", PROPOSED: "مقترح", SUPERSEDED: "مستبدل", RETIRED: "متقاعد", ARCHIVED: "مؤرشف",
  ACTIVE: "نشط", INACTIVE: "غير نشط", DISABLED: "معطل", SUSPENDED: "موقوف", EXPIRED: "منتهي الصلاحية", REVOKED: "ملغى",
  READY: "جاهز", READY_FOR_ANALYSIS: "جاهز للتحليل", READY_TO_STAGE: "جاهز للتجهيز", STAGED: "مجهّز", STAGING: "قيد التجهيز",
  VALID: "صالح", INVALID: "غير صالح", VALIDATED: "تم التحقق", VALIDATING: "قيد التحقق", UNVALIDATED: "غير متحقق منه",
  VERIFIED: "موثّق", QUALIFIED: "مؤهل", UNQUALIFIED: "غير مؤهل", INTEGRITY_FAILED: "فشل التحقق من السلامة",
  PUBLISHED: "منشور", PUBLISHED_AND_VERIFIED: "منشور وموثّق", DISCOVERED: "مكتشف", CANDIDATE: "مرشح",
  AVAILABLE: "متاح", UNAVAILABLE: "غير متاح", NOT_AVAILABLE: "غير متاح", NOT_CONFIGURED: "غير مهيأ", CHECKING: "جارٍ الفحص",
  NOT_CHECKED: "لم يُفحص", NOT_APPLICABLE: "غير منطبق", NOT_REQUIRED: "غير مطلوب", NOT_ASSESSED: "لم يُقيَّم",
  NOT_RECORDED: "غير مسجل", NOT_DOCUMENTED: "غير موثّق", NOT_DETERMINED: "غير محدد", NO_DATA: "لا توجد بيانات",
  UNKNOWN: "غير معروف", UNREAD: "غير مقروء", READ: "مقروء", RESOLVED: "تم الحل", PLANNED: "مخطط",
  RECORDED: "مسجل", MISSING: "مفقود", PARTIAL: "جزئي", NORMALIZED: "مُطبّع", COMMITTED: "معتمد", RESERVED: "محجوز",
  CONFLICTED: "متعارض", SELECTED: "محدد", UNRESOLVED: "غير محلول", CURRENT: "حالي", ALTERNATE_ID: "معرّف بديل",
  MET: "مستوفى", NOT_MET: "غير مستوفى", INSUFFICIENT_DATA: "بيانات غير كافية", INSUFFICIENT_EVIDENCE: "أدلة غير كافية",
  SUCCESS_NO_MATCH: "لا توجد نتائج", NO_MATCH: "لا يوجد تطابق", QUERY_FAILED: "فشل الاستعلام", EXHAUSTED: "مستنفد",
  ARTIFACT_UPLOADED: "تم رفع الملف", SPECIMEN_REGISTERED: "تم تسجيل العينة", CONVERTED: "محوّل", PAID: "مدفوع", TRIAL: "تجريبي",
  // Classification and evidence
  PATHOGENIC: "ممرض", LIKELY_PATHOGENIC: "مرجح الإمراض", VUS: "متغير غير محدد الأهمية", LIKELY_BENIGN: "مرجح الحميدية",
  BENIGN: "حميد", STANDALONE: "مستقل", VERY_STRONG: "قوي جداً", STRONG: "قوي", MODERATE: "متوسط", SUPPORTING: "داعم",
  SUPPORTS: "يدعم", CONTRADICTS: "يناقض", CONSISTENT: "متسق", INCONSISTENT: "غير متسق", NOT_CONSISTENT: "غير متسق",
  DISCORDANT: "متعارض", INCONCLUSIVE: "غير حاسم", POSITIVE: "إيجابي", NEGATIVE: "سلبي", UNEXPECTED: "غير متوقع",
  HIGHLY_SPECIFIC: "محدد للغاية", CONSISTENT_NOT_SPECIFIC: "متسق وغير محدد", REPORT: "إبلاغ", DO_NOT_REPORT: "عدم الإبلاغ",
  TIER_1: "المستوى 1", TIER_2: "المستوى 2", TIER_3: "المستوى 3", UNTIERED: "دون مستوى",
  // Inheritance, genotype, family
  AUTOSOMAL_DOMINANT: "جسمي سائد", AUTOSOMAL_RECESSIVE: "جسمي متنحٍ", X_LINKED: "مرتبط بالكروموسوم X",
  MITOCHONDRIAL: "ميتوكوندري", DE_NOVO: "مستجد", HOMOZYGOUS: "متماثل الزيجوت", HET: "متغاير الزيجوت",
  HOM_ALT: "متماثل للبديل", HOM_REF: "متماثل للمرجع", HEMI: "نصف الزيجوت", CIS: "على نفس الكروموسوم", TRANS: "على كروموسومين",
  MOTHER: "الأم", FATHER: "الأب", SIBLING: "شقيق", CHILD: "ابن/ابنة", MATERNAL_RELATIVE: "قريب من جهة الأم",
  PATERNAL_RELATIVE: "قريب من جهة الأب", PROBAND: "المريض الأساسي", RELATIVE: "قريب",
  AFFECTED: "مصاب", UNAFFECTED: "غير مصاب", MALE: "ذكر", FEMALE: "أنثى", NO_CALL: "دون استدعاء", PARTIAL_CALL: "استدعاء جزئي",
  // Phenotype
  PRESENT: "موجود", ABSENT: "غائب", EXCLUDED: "مستبعد", CONSIDERED: "قيد النظر", SUSPECTED: "مشتبه", CONFIRMED: "مؤكد",
  RULED_OUT: "مستبعد", LEFT: "أيسر", RIGHT: "أيمن", BILATERAL: "ثنائي الجانب", UNILATERAL: "أحادي الجانب", MIDLINE: "خط الوسط",
  CONTINUOUS: "مستمر", EPISODIC: "نوبي", RECURRENT: "متكرر", PROGRESSIVE: "مترقٍ", REGRESSIVE: "متراجع", STATIC: "ثابت",
  HOURS: "ساعات", DAYS: "أيام", WEEKS: "أسابيع", MONTHS: "أشهر", YEARS: "سنوات",
  CLINICAL_INPUT: "إدخال سريري", CLINICIAN_EXAMINATION: "فحص الطبيب", MEDICAL_RECORD: "السجل الطبي",
  FAMILY_HISTORY: "التاريخ العائلي", LABORATORY_REPORT: "تقرير مختبر", PATIENT_REPORTED: "أبلغ عنه المريض", OTHER: "أخرى",
  // Roles
  ADMIN: "مسؤول", ORGANIZATION_ADMIN: "مسؤول المؤسسة", CLINICAL_GENETICIST: "أخصائي الوراثة السريرية",
  BIOINFORMATICIAN: "أخصائي المعلوماتية الحيوية", LAB_SCIENTIST: "عالم مختبر", READ_ONLY: "قراءة فقط", OK: "يعمل", PLATFORM_ADMIN: "مسؤول المنصة", LAB_DIRECTOR: "مدير المختبر", LAB_MANAGER: "مدير المختبر",
  ANALYST: "محلل", REVIEWER: "مراجع", MEDICAL_REVIEWER: "مراجع طبي", AUDITOR: "مدقق", CLINICAL_REVIEWER: "مراجع سريري",
  // Workflow steps
  NORMALIZE: "التطبيع", NORMALIZATION: "التطبيع", ANNOTATE: "التوصيف", ANNOTATION: "التوصيف", POPULATION: "التكرار السكاني",
  BUILD_EVIDENCE: "بناء الأدلة", ACMG_ASSESSMENT: "تقييم ACMG", REPORTABILITY: "قابلية الإبلاغ", EVIDENCE: "الأدلة",
  POPULATION_FREQUENCY: "التكرار السكاني", LITERATURE: "الأدبيات", FUNCTIONAL: "وظيفي", FUNCTIONAL_EVIDENCE: "أدلة وظيفية",
  COMPUTATIONAL: "حسابي", COMPUTATIONAL_PREDICTOR: "متنبئ حسابي", SPLICING: "التضفير", SPLICING_PREDICTOR: "متنبئ التضفير",
  CLINICAL_DATABASE: "قاعدة بيانات سريرية", GENE_DISEASE: "جين ومرض", GENE_PANEL: "لوحة جينات", PHENOTYPE: "النمط الظاهري",
  PHENOTYPE_ONTOLOGY: "أنطولوجيا النمط الظاهري", DISEASE_ONTOLOGY: "أنطولوجيا الأمراض", DOSAGE_SENSITIVITY: "حساسية الجرعة",
  FAMILY_SEGREGATION: "الانعزال العائلي", REFERENCE: "المرجع", REFERENCE_PACKAGE: "حزمة مرجعية", ANNOTATION_ENGINE: "محرك التوصيف",
  ANNOTATION_CACHE: "ذاكرة التوصيف", LABORATORY_POLICY: "سياسة المختبر", SPECIFICATION: "المواصفة", ACMG_SPECIFICATION: "مواصفة ACMG",
  ACMG_RULE_SPECIFICATION: "مواصفة قواعد ACMG", INTERNAL_LAB_EVIDENCE: "أدلة المختبر الداخلية", CLINICAL_REVIEW: "مراجعة سريرية",
  // Files and reports
  VCF: "VCF", ANNOTATED_VCF: "VCF موصّف", NORMALIZED_VCF: "VCF مُطبّع", REPORT_PDF: "تقرير PDF", AUDIT_PACKAGE: "حزمة التدقيق",
  VCF_INDEX_TBI: "فهرس TBI", VCF_INDEX_CSI: "فهرس CSI", JSON: "JSON",
  // Actions and decisions
  ACCEPT: "قبول", REJECT: "رفض", OVERRIDE: "تجاوز", CONTINUE: "متابعة", CONTINUE_WITH_LIMITATION: "متابعة مع قيود",
  REQUEST_MORE_EVIDENCE: "طلب أدلة إضافية", MORE_EVIDENCE: "أدلة إضافية", REQUEST_LAB_ACTION: "طلب إجراء من المختبر",
  REJECT_AND_RETRY: "رفض وإعادة المحاولة", WAIT_FOR_RESOURCE: "انتظار المورد", BLOCK: "حظر",
  // Population coverage
  ABSENT_AT_CALLED_SITE: "غائب في موقع مُستدعى", SITE_NOT_CALLED_IN_SOURCE: "الموقع غير مُستدعى في المصدر",
  NOT_COVERED: "غير مغطى", SITE_LEVEL_ONLY: "على مستوى الموقع فقط",
  // Caller eligibility
  SAMPLE_LEVEL: "على مستوى العينة", INELIGIBLE: "غير مؤهل", RESTRICTED: "مقيّد", LOCAL: "محلي", PUBLIC: "عام",
};

const ENUM_EN: Record<string, string> = {
  VUS: "VUS", PATHOGENIC: "Pathogenic", LIKELY_PATHOGENIC: "Likely pathogenic", LIKELY_BENIGN: "Likely benign",
  BENIGN: "Benign", NOT_ASSESSED: "Not assessed", DO_NOT_REPORT: "Do not report",
};
// Acronyms and product names keep their own spelling inside sentence-case labels.
const TOKENS: Record<string, string> = {
  vus: "VUS", acmg: "ACMG", vcf: "VCF", qc: "QC", hpo: "HPO", snv: "SNV", indel: "indel", id: "ID", api: "API",
  grch37: "GRCh37", grch38: "GRCh38", wes: "WES", wgs: "WGS", dna: "DNA", clinvar: "ClinVar", gnomad: "gnomAD",
  clingen: "ClinGen", vep: "VEP", tbi: "TBI", csi: "CSI", mondo: "MONDO", omim: "OMIM", hgvs: "HGVS", mane: "MANE",
};

/** Sentence case for enumerated values ("REQUIRES_REVIEW" → "Requires review"). */
export function englishLabel(value: unknown): string {
  if (value == null || value === "") return "—";
  const raw = String(value);
  const known = ENUM_EN[raw.toUpperCase()];
  if (known) return known;
  const words = raw.toLowerCase().split(/[_\s]+/).filter(Boolean).map((w) => TOKENS[w] ?? w);
  if (!words.length) return "—";
  const first = words[0];
  words[0] = TOKENS[first.toLowerCase()] ? first : first.charAt(0).toUpperCase() + first.slice(1);
  return words.join(" ");
}

export function enumLabel(language: AppLanguage, value: unknown): string {
  if (value == null || value === "") return "—";
  const english = englishLabel(value);
  const arabic = ENUM_AR[String(value).toUpperCase()];
  return language === "ar" && arabic ? arabic : english;
}
