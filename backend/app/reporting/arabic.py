"""Arabic wording of the printed report.

The stored report content stays English, because it is part of the signed record; only the printed page is translated.
A text without a translation is printed as it is, so nothing is lost. Text written by people (interpretation, indication,
laboratory statements) is never changed. Names, positions and HGVS stay in Latin letters.
"""
from __future__ import annotations

import html
import json
import re
from functools import lru_cache
from pathlib import Path

CLASSES = {"PATHOGENIC": "ممرض", "LIKELY_PATHOGENIC": "مرجح الإمراض", "VUS": "متغير غير محدد الأهمية",
           "UNCERTAIN_SIGNIFICANCE": "متغير غير محدد الأهمية", "LIKELY_BENIGN": "مرجح الحميدية", "BENIGN": "حميد"}
_CLASS = "|".join(CLASSES)
_CLASS_WORDS = {k.replace("_", " ").lower(): v for k, v in CLASSES.items()}
MONTHS = dict(zip("January February March April May June July August September October November December".split(),
                  "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()))
_TIME = rf"\d{{1,2}} (?:{'|'.join(MONTHS)}) \d{{4}}, \d\d:\d\d UTC"

# Headings, column names and whole sentences.
TEXTS = {
    "Patient:": "المريض:", "Date of birth:": "تاريخ الميلاد:", "Sex:": "الجنس:", "MRN:": "رقم الملف الطبي:",
    "Ordering clinician:": "الطبيب الطالب:", "Case:": "الحالة:", "Analysis:": "التحليل:", "Test:": "الفحص:",
    "Specimen:": "العينة:", "Indication:": "دواعي الفحص:", "Reference:": "الجينوم المرجعي:", "Findings:": "النتائج:",
    "REVISED REPORT": "تقرير معدّل", "What changed:": "ما الذي تغيّر:", "Also different:": "اختلافات أخرى:", "Reason:": "السبب:",
    "the reported variants, their classes and conditions are the same as before.": "المتغيرات المدرجة وتصنيفاتها والأمراض المرتبطة بها كما كانت.",
    "Final Result": "النتيجة النهائية", "Authorized signatory:": "الموقّع المخوّل:", "Report issued:": "تاريخ إصدار التقرير:",
    "Not for clinical release": "غير صالح للاستخدام السريري", "Authorized signout": "توقيع معتمد",
    "— This draft is not authorized for release.": "— هذه مسودة غير معتمدة للإصدار.",
    "— Authorized sign-out is recorded. Clinical use remains subject to laboratory-specific validation and applicable quality/regulatory controls.":
        "— سُجّل التوقيع المعتمد. يبقى الاستخدام السريري خاضعًا لتحقق المختبر ولضوابط الجودة والأنظمة المعمول بها.",
    "Result: pathogenic or likely pathogenic variant found": "النتيجة: وُجد متغير ممرض أو مرجح الإمراض",
    "Result: variant of uncertain significance found": "النتيجة: وُجد متغير غير محدد الأهمية",
    "Result: no pathogenic variant reported": "النتيجة: لم يُدرج أي متغير ممرض",
    "Result: negative, no reportable variant found": "النتيجة: سلبية، لم يوجد متغير يستوجب الإدراج",
    "No variant in the laboratory's interpretation scope met the reporting criteria. This result does not exclude variants outside the analytical scope or in regions of insufficient coverage.":
        "لم يستوفِ أي متغير ضمن نطاق تفسير المختبر معايير الإدراج. لا تستبعد هذه النتيجة وجود متغيرات خارج نطاق الفحص أو في مناطق تغطيتها غير كافية.",
    "Gene": "الجين", "Variant": "المتغير", "Zygosity": "حالة الزيجوت", "Zygosity:": "حالة الزيجوت:",
    "Confirmation by a second method:": "التأكيد بطريقة ثانية:", "Not required": "غير مطلوب", "Waived": "تم التنازل عنه", "Pending": "قيد الانتظار",
    "Associated condition": "المرض المرتبط", "Associated condition:": "المرض المرتبط:", "Classification": "التصنيف",
    "Interpretation and recommendations": "التفسير والتوصيات", "Interpretation": "التفسير", "Clinical features": "العلامات السريرية",
    "Clinical question:": "السؤال السريري:", "Present:": "موجودة:", "Excluded:": "مستبعدة:", "Genomic:": "الموقع الجينومي:",
    "Transcript:": "النسخة:", "Transcript selection:": "اختيار النسخة:", "Annotation provenance": "مصدر التعليق",
    "No annotation provenance recorded": "لم يُسجّل مصدر التعليق", "Reportability:": "قابلية الإبلاغ:", "Report": "يُدرج في التقرير",
    "Do not report": "لا يُدرج في التقرير", "Not determined": "غير محدد", "ACMG Evidence": "أدلة ACMG", "Criterion": "المعيار",
    "Status": "الحالة", "Strength": "القوة", "Basis": "الأساس", "Applied": "مطبّق", "Met (reviewed)": "مستوفى (بعد المراجعة)",
    "Met (modified on review)": "مستوفى (عُدّل عند المراجعة)", "Not met (rejected on review)": "غير مستوفى (رُفض عند المراجعة)",
    "Not evaluated": "لم يُقيَّم", "Stand-alone": "مستقل", "Not used for this classification.": "لم تُستخدم في هذا التصنيف.",
    "No criterion records": "لا توجد معايير مسجلة", "Population Context": "التكرار السكاني", "Population": "المجموعة السكانية",
    "Availability": "التوفر", "Source": "المصدر", "AF": "التكرار الأليلي", "GT": "النمط الجيني",
    "No population observations": "لا توجد بيانات سكانية", "Family observations": "نتائج العائلة",
    "These are recorded family observations for review; they do not by themselves establish inheritance, segregation, pathogenicity, or causality.":
        "هذه نتائج مسجلة للعائلة لغرض المراجعة؛ ولا تثبت وحدها نمط الوراثة أو الانعزال العائلي أو الإمراض أو السببية.",
    "Family member": "فرد العائلة", "Phase": "التموضع", "Allele observed": "الأليل الملاحظ", "Phenotype status": "حالة الأعراض",
    "Family VCF": "ملف VCF العائلي", "Entered by a reviewer": "أدخله مراجع", "Family context": "بيانات العائلة",
    "Pedigree details are provided as recorded and have not been independently verified by SIRALOOM.":
        "بيانات شجرة العائلة كما سُجّلت، ولم يتحقق منها SIRALOOM بصورة مستقلة.",
    "Member": "الفرد", "Relationship to proband": "صلة القرابة بالمريض", "Sex": "الجنس", "Affected status": "حالة الإصابة",
    "Sampled": "أُخذت عينة", "Yes": "نعم", "No": "لا", "No pedigree members recorded": "لم يُسجّل أفراد في شجرة العائلة",
    "No parent/child relationships recorded": "لم تُسجّل صلات بين الوالدين والأبناء", "Technical Quality Assessment": "تقييم الجودة التقنية",
    "No technical QC assessment recorded for this report.": "لم يُسجّل تقييم للجودة التقنية لهذا التقرير.", "Gate:": "بوابة الجودة:",
    "Evaluated QC rules": "قواعد الجودة المقيَّمة", "No rules evaluated": "لم تُقيَّم أي قاعدة", "Metric": "المقياس", "Value": "القيمة",
    "Result": "النتيجة", "Rule": "القاعدة", "QC observation provenance": "مصدر قيم الجودة", "Source version": "إصدار المصدر",
    "Artifact SHA-256": "بصمة الملف SHA-256", "No observation provenance recorded": "لم يُسجّل مصدر للقيم",
    "Laboratory QC values": "قيم الجودة من المختبر", "Methodology": "المنهجية",
    "Variant caller declared in the delivered file:": "برنامج استدعاء المتغيرات المذكور في الملف المسلَّم:",
    "SIRALOOM Germline Variant Interpretation (SNV/INDEL from VCF). The product's analytical scope is fixed to SNV and INDEL; the report records the exact reference, resource, and workflow versions used.":
        "تفسير المتغيرات الوراثية بواسطة SIRALOOM (متغيرات SNV وINDEL من ملف VCF). يقتصر نطاق المنتج على SNV وINDEL؛ ويسجل التقرير الإصدارات الدقيقة للجينوم المرجعي والمصادر وسير العمل.",
    "SNV and INDEL from VCF. The report records the exact reference, resource, and workflow versions used.":
        "متغيرات SNV وINDEL من ملف VCF. يسجل التقرير الإصدارات الدقيقة للجينوم المرجعي والمصادر وسير العمل المستخدمة.",
    "Kind of change:": "نوع التغير:", "Copy-number loss": "فقد في عدد النسخ", "Copy-number gain": "زيادة في عدد النسخ", "Copy number:": "عدد النسخ:",
    "Protein-coding genes:": "الجينات المشفرة للبروتين:", "Population frequency:": "التكرار في السكان:", "HGVS g.:": "HGVS g.:", "Points": "النقاط",
    "Meaning": "المعنى", "Sum of points:": "مجموع النقاط:", "No protein-coding gene": "لا يوجد جين مشفر للبروتين",
    "No population source for copy-number variants was installed": "لم يُثبَّت مصدر لتكرارات تغيرات عدد النسخ في السكان",
    "No population variant that covers this one was found": "لم يُعثر على تغير سكاني يغطي هذا التغير",
    "Copy-number losses and gains from VCF. The points of ACMG/ClinGen 2020 (PMID 31690835) for gene content, established dosage sensitivity, number of genes and common population variation were proposed from the data versions listed; points for published cases and for the family were entered by the reviewer, who decided on the class.":
        "فقد وزيادة في عدد النسخ من ملف VCF. اقتُرحت نقاط ACMG/ClinGen 2020 (PMID 31690835) لمحتوى الجينات والحساسية المثبتة للجرعة وعدد الجينات والتغير الشائع في السكان من إصدارات البيانات المذكورة؛ وأدخل المراجع نقاط الحالات المنشورة والعائلة وقرر التصنيف.",
    "Copy-number interpretation": "تفسير تغيرات عدد النسخ",
    "Findings in the same gene": "نتائج في الجين نفسه", "Small variant": "المتغير الصغير", "Copy-number change": "تغير عدد النسخ", "Together": "معًا",
    "Mitochondrial DNA interpretation": "تفسير DNA الميتوكوندريا",
    "HGVS m.:": "HGVS m.:",
    "Protein change:": "تغير البروتين:",
    "Level of heteroplasmy:": "نسبة تغاير البلازما:",
    "Measured in:": "قيست في:",
    "The level can differ between tissues and change with age. A low level in blood does not exclude a high level in muscle or brain.": "قد تختلف النسبة بين الأنسجة وتتغير مع العمر. ولا تستبعد النسبة المنخفضة في الدم نسبة مرتفعة في العضلات أو الدماغ.",
    "Criteria": "المعايير", "No criterion is met": "لم يتحقق أي معيار",
    "not stated in the file": "غير مذكورة في الملف",
    "Small variants of the mitochondrial genome (reference NC_012920.1) from VCF, with the level of heteroplasmy given by the variant caller. The ACMG/AMP criteria for mitochondrial DNA of 2020 (PMID 32906214, ClinGen GN015) for frequency, new stops, shifts of the reading frame and silent changes were proposed from the data versions listed; all other criteria were entered by the reviewer, who decided on the class.": "متغيرات صغيرة في جينوم الميتوكوندريا (المرجع NC_012920.1) من ملف VCF، مع نسبة تغاير البلازما التي ذكرها برنامج استدعاء المتغيرات. اقتُرحت معايير ACMG/AMP الخاصة بـ DNA الميتوكوندريا لعام 2020 (PMID 32906214، ClinGen GN015) للتكرار وكودونات التوقف الجديدة وانزياحات إطار القراءة والتغيرات الصامتة من إصدارات البيانات المذكورة؛ وأدخل المراجع جميع المعايير الأخرى وقرر التصنيف.",
    "Duplicated gene interpretation": "تفسير الجينات المتكررة",
    "Duplicated genes": "جينات متكررة",
    "Method:": "الطريقة:",
    "Result:": "النتيجة:",
    "Basis of the class:": "أساس التصنيف:",
    "Copy numbers and changes of genes that have a near copy in the genome were measured by the method named with the result, not by SIRALOOM. Their meaning was taken from the publications named with each gene. The reviewer decided on the class.": "قيست أعداد النسخ والتغيرات في جينات لها نسخة قريبة في الجينوم بالطريقة المذكورة مع النتيجة، وليس بواسطة SIRALOOM. وأُخذ معناها من المنشورات المذكورة مع كل جين. وقرر المراجع التصنيف.",
    "Repeat expansion interpretation": "تفسير تمدد التكرارات",
    "Repeat expansions": "تمدد التكرارات",
    "Repeats": "عدد التكرارات",
    "Normal length:": "طول طبيعي:",
    "No reliable result:": "لا نتيجة موثوقة:",
    "Not in the file, not examined:": "غير موجود في الملف، لم يُفحص:",
    "Repeat lengths at known disease loci were read from the VCF of the laboratory's repeat caller and compared with the ranges in STRchive (PMID 40140942). The reviewer decided on the class.": "قُرئت أطوال التكرارات في المواضع المرضية المعروفة من ملف VCF لبرنامج التكرارات في المختبر، وقورنت بالنطاقات في STRchive (PMID 40140942). وقرر المراجع التصنيف.",
    "Rearrangement interpretation": "تفسير إعادة الترتيب",
    "Inversions, translocations and insertions": "الانقلابات والانتقالات والإدراجات",
    "Change": "التغير",
    "No change of this kind is reported.": "لم يُبلَّغ عن أي تغير من هذا النوع.",
    "Inversions, translocations and insertions were read from the VCF of the laboratory's structural-variant caller. Their ends were compared with the genes of MANE, with ClinGen dosage sensitivity and, when installed, with gnomAD-SV. There is no point system for these changes; the reviewer decided on the class.": "قُرئت الانقلابات والانتقالات والإدراجات من ملف VCF لبرنامج المتغيرات البنيوية في المختبر. وقورنت أطرافها بجينات MANE وبحساسية الجرعة لدى ClinGen وبـ gnomAD-SV إن كان مثبّتًا. لا يوجد نظام نقاط لهذه التغيرات؛ وقرر المراجع التصنيف.",
    "Chromosome number interpretation": "تفسير عدد الكروموسومات",
    "Number of chromosomes": "عدد الكروموسومات",
    "Chromosome": "الكروموسوم",
    "Mosaic:": "فسيفسائي:",
    "Only a part of the cells carries this change": "يحمل جزء من الخلايا فقط هذا التغير",
    "The number of copies of each chromosome was measured by the method named with the result, not by SIRALOOM. Its meaning was taken from the publications named with each chromosome. The reviewer decided on the class.": "قيس عدد نسخ كل كروموسوم بالطريقة المذكورة مع النتيجة، وليس بواسطة SIRALOOM. وأُخذ معناه من المنشورات المذكورة مع كل كروموسوم. وقرر المراجع التصنيف.",
    "Pharmacogenomic interpretation": "تفسير الجينات والأدوية",
    "Genes and medicines": "الجينات والأدوية",
    "Medicines with special advice": "أدوية لها نصيحة خاصة",
    "Medicine": "الدواء",
    "Advice of CPIC": "نصيحة CPIC (بالإنجليزية)",
    "Strength": "القوة",
    "Genes": "الجينات",
    "No medicine with special advice by the examined genes.": "لا دواء له نصيحة خاصة بحسب الجينات المفحوصة.",
    "Medicines with the usual advice": "أدوية لها النصيحة المعتادة",
    "No advice, because a gene has no certain result:": "لا نصيحة، لأن أحد الجينات بلا نتيجة مؤكدة:",
    "CPIC gives no advice for this result:": "لا يقدم CPIC نصيحة لهذه النتيجة:",
    "Do not stop or change a medicine without the doctor who prescribed it.": "لا توقف دواءً ولا تغيّره دون الطبيب الذي وصفه.",
    "The advice is quoted word for word from CPIC, in English. Newer advice may exist at www.clinpgx.org.": "النصيحة منقولة حرفيًا من CPIC بالإنجليزية. وقد توجد نصائح أحدث في www.clinpgx.org.",
    "The genotypes were determined by the method named with the result, not by SIRALOOM. The function of the alleles, the phenotypes and the advice for medicines were taken unchanged from the CPIC database of the date named with the result.": "حُددت الأنماط الجينية بالطريقة المذكورة مع النتيجة، وليس بواسطة SIRALOOM. وأُخذت وظيفة الأليلات والأنماط الظاهرية ونصائح الأدوية دون تغيير من قاعدة بيانات CPIC بالتاريخ المذكور مع النتيجة.",
    "Further analyses in this report": "تحاليل أخرى في هذا التقرير", "SNV and indel interpretation": "تفسير متغيرات SNV وindel",
    "Component": "المكوّن", "Resource": "المصدر", "Version": "الإصدار", "Qualification": "التأهيل",
    "ACMG rule specification": "مواصفة قواعد ACMG", "Annotation engine": "برنامج التعليق", "Clinical database": "قاعدة البيانات السريرية",
    "Phenotype ontology": "مصطلحات الأعراض", "Reference package": "الجينوم المرجعي", "Toolchain": "أدوات المعالجة", "Workflow": "سير العمل",
    "Gene disease": "علاقة الجين بالمرض", "Test Scope": "نطاق الفحص",
    "No gene panel selected: all genes in the VCF were analyzed.": "لم تُختر لوحة جينات: حُللت جميع الجينات في ملف VCF.",
    "Variants in other genes were not interpreted.": "لم تُفسَّر المتغيرات في الجينات الأخرى.",
    "Product Analytical Scope": "نطاق المنتج التحليلي",
    "This report covers SNV and INDEL findings analyzed by SIRALOOM. CNV, structural variant, mitochondrial, and repeat-expansion findings are outside this product's analytical scope and were not analyzed.":
        "يغطي هذا التقرير متغيرات SNV وINDEL التي حللها SIRALOOM. أما تغيرات عدد النسخ (CNV) والمتغيرات البنيوية ومتغيرات الميتوكوندريا وتمدد التكرارات فهي خارج نطاق المنتج ولم تُحلَّل.",
    "Limitations": "القيود", "Residual risk:": "الخطر المتبقي:",
    # The validation behind each analysis of this report.
    "Validation of these analyses": "التحقق من هذه التحاليل", "Validation document": "مستند التحقق",
    "Approved": "الاعتماد", "What the evidence supports": "ما يدعمه الدليل",
    "The laboratory holds the validation study named here, with its measured agreement, repeatability and limit of detection. An analysis with no study named here is one this report makes no validation claim for.":
        "يحتفظ المختبر بدراسة التحقق المسماة هنا، بما قاسته من مطابقة وقابلية للتكرار وحد للكشف. وأي تحليل لا تُسمى له دراسة هنا هو تحليل لا يدّعي هذا التقرير تحققًا له.",
    "A negative result does not exclude a genetic cause for the indication. Variants may be missed in regions of low coverage, in genes or variant classes outside the test scope, or when evidence available at the time of analysis is insufficient to classify them.":
        "لا تستبعد النتيجة السلبية وجود سبب جيني. قد تفوت متغيرات في مناطق منخفضة التغطية، أو في جينات أو أنواع متغيرات خارج نطاق الفحص، أو عندما لا تكفي الأدلة المتاحة وقت التحليل لتصنيفها.",
    "References": "المراجع", "No case-specific references recorded.": "لم تُسجّل مراجع خاصة بالحالة.",
    "LABORATORY NOT CONFIGURED": "لم تُدخل بيانات المختبر", "Not recorded": "غير مسجل", "Not reported": "غير مذكور",
    "No gene-disease association recorded for this analysis": "لم تُسجّل علاقة بين الجين ومرض في هذا التحليل",
    "Runs of homozygosity": "مقاطع متماثلة الزيجوت", "Trio mendelian error rate": "معدل مخالفة الوراثة المندلية في الثلاثي",
    "Mean coverage of the target (×)": "متوسط تغطية المنطقة المستهدفة (×)", "Mean coverage of the genome (×)": "متوسط تغطية الجينوم (×)",
    "Mean coverage (×)": "متوسط التغطية (×)", "Contamination (%)": "التلوث (%)", "Duplicate reads (%)": "القراءات المكررة (%)",
    "Not found": "غير موجود", "No family genotype observations recorded": "لم تُسجّل أنماط جينية للعائلة",
    "Disease phenotype association": "علاقة المرض بالأعراض", "ClinGen gene disease validity": "صحة علاقة الجين بالمرض (ClinGen)",
    "Coverage of each gene (%)": "تغطية كل جين (%)", "Requisition": "رقم الطلب", "Whole blood": "دم كامل", "Lab coverage report": "تقرير التغطية من المختبر",
    "Sample genetic sex check": "فحص الجنس الوراثي للعينة", "Genotype fingerprint match": "مطابقة البصمة الجينية للعينة",
    "Allele balance contamination screen": "فحص التلوث من توازن الأليلات",
    "Final report": "التقرير النهائي", "Test scope and limitations": "نطاق الفحص والقيود", "Collected:": "تاريخ أخذ العينة:", "Received:": "تاريخ استلام العينة:", "Variant details": "تفاصيل المتغير",
    "Genomic position": "الموقع الجينومي", "Transcript": "النسخة", "DNA change": "التغير في DNA", "Protein change": "التغير في البروتين",
    "Evaluated and not met:": "قُيّمت ولم تُستوفَ:", "Not evaluated:": "لم تُقيَّم:", "Data sources:": "مصادر البيانات:", "Sample quality:": "جودة العينة:", "Analysis": "التحليل",
    "Secondary finding": "نتيجة ثانوية", "Secondary findings": "النتائج الثانوية",
    "Small variants (SNV and indel) in the laboratory's variant file were annotated, filtered and reviewed, and classified with the ACMG/AMP criteria.":
        "أُضيفت البيانات إلى المتغيرات الصغيرة (SNV وindel) في ملف متغيرات المختبر، ثم رُشّحت ورُوجعت وصُنّفت وفق معايير ACMG/AMP.",
    "Homozygous": "متماثل الزيجوت", "Unknown": "غير معروف", "Unavailable": "غير متاح",
}

ORIGINS = {
    "inherited from the mother": "موروث من الأم", "inherited from the father": "موروث من الأب", "present in both parents": "موجود لدى الوالدين",
    "not found in either parent (de novo)": "لم يُعثر عليه لدى أي من الوالدين (طفرة مستجدة)",
    "not found in the recorded parents; the family check says that they do not fit the patient, so de novo is not established": "لم يُعثر عليه لدى الوالدين المسجلين؛ يبين فحص العائلة أنهما لا يتوافقان مع المريض، لذا لم يثبت أنه طفرة مستجدة",
    "present in the mother; no genotype for the father": "موجود لدى الأم؛ لا يوجد نمط جيني للأب",
    "present in the father; no genotype for the mother": "موجود لدى الأب؛ لا يوجد نمط جيني للأم",
}
_ZYGOSITY = {"Both alleles changed": "الأليلان متغيران", "Heterozygous": "متغاير الزيجوت", "Homozygous": "متماثل الزيجوت", "Hemizygous": "نصف الزيجوت", "Homoplasmic": "متجانس البلازما", "Heteroplasmic": "متغاير البلازما", "Not recorded": "غير مسجل"}
_INHERITANCE = {"Autosomal dominant": "وراثة جسمية سائدة", "Autosomal recessive": "وراثة جسمية متنحية", "X-linked": "مرتبط بالكروموسوم X",
                "Mitochondrial": "وراثة ميتوكوندرية"}


# Kinds of records that are named in the report but not interpreted (domain.record_disposition.KINDS).
_RECORDS = {
    "structural variant record(s)": "سجلات متغيرات بنيوية", "copy-number record(s)": "سجلات تغير عدد النسخ",
    "repeat-expansion record(s)": "سجلات تمدد التكرارات", "mitochondrial record(s)": "سجلات ميتوكوندريا",
    "gVCF record(s) with an unresolved alternate allele": "سجلات gVCF بأليل بديل غير محسوم",
    "record(s) of a deletion described elsewhere whose deletion was not found in the file": "سجلات لحذف موصوف في موضع آخر ولم يوجد الحذف نفسه في الملف",
    "symbolic allele(s) written in the same record as an interpreted variant": "أليلات رمزية مكتوبة في السجل نفسه مع متغير مفسَّر",
    "telomere coordinate record(s)": "سجلات عند أطراف الكروموسومات", "record(s) after the end of a chromosome": "سجلات بعد نهاية الكروموسوم",
}


_KINDS = {"SNV": "SNV", "INDEL": "INDEL", "CNV": "تغيرات عدد النسخ", "structural variant": "المتغيرات البنيوية",
          "mitochondrial": "متغيرات الميتوكوندريا", "repeat-expansion": "تمدد التكرارات", "duplicated gene": "جينات متكررة",
          "chromosome number": "عدد الكروموسومات", "drug response": "الاستجابة للأدوية"}


def _kinds(text: str) -> str:
    return "، ".join(_KINDS.get(k, k) for k in re.split(r", | and ", text))


def _analyses(text: str) -> str:
    return "، ".join(TEXTS.get(name, name) for name in text.split(", "))


def _records(text: str) -> str:
    """'3 structural variant record(s), 12 mitochondrial record(s)' with the number behind each kind."""
    shown = []
    for part in text.split(", "):
        count, _, kind = part.partition(" ")
        shown.append(f"{_RECORDS[kind]} (العدد: {count})" if kind in _RECORDS else part)
    return "، ".join(shown)


_GATE = {"Pass with warnings": "اجتاز مع تحذيرات", "Not assessed": "لم يُقيَّم", "Pass": "اجتاز", "Warning": "تحذير", "Fail": "لم يجتز", "Not evaluated": "لم يُقيَّم", "Requires review": "يحتاج إلى مراجعة"}


def _time(text: str) -> str:
    return re.sub("|".join(MONTHS), lambda m: MONTHS[m[0]], text)


def _class(code: str) -> str:
    return f"{CLASSES[code]} ({code.replace('_', ' ')})"


def _zygosity(match: re.Match) -> str:
    return _ZYGOSITY[match[1]] + (match[2] or "") + (f"؛ {ORIGINS[match[3]]}" if match[3] else "")


# Whole texts with variable parts. The function receives the match.
PATTERNS = [(re.compile(f"^{p}$", re.S), f) for p, f in (
    (rf"({_CLASS})", lambda m: _class(m[1])),
    (rf"(\S+) — ({_CLASS})", lambda m: f"{m[1]} — {_class(m[2])}"),
    (rf"(Chromosomes? .+?) — ({_CLASS})", lambda m: f"{translate(m[1])} — {_class(m[2])}"),
    (rf"({'|'.join(_ZYGOSITY)})( \([^)]*\))?(?:; ({'|'.join(re.escape(o) for o in ORIGINS)}))?", _zygosity),
    (r"(\d+) reportable variant\(s\); see Findings\.", lambda m: f"عدد المتغيرات المدرجة: {m[1]}؛ انظر النتائج."),
    (rf"— This report replaces report version (\d+)(?:, issued ({_TIME}))?\. Please do not use the earlier version\.",
     lambda m: f"— يحل هذا التقرير محل الإصدار {m[1]}" + (f" الصادر في {_time(m[2])}" if m[2] else "") + ". يُرجى عدم استخدام الإصدار السابق."),
    (r"(.+): newly reported \((.+)\)", lambda m: f"{m[1]}: أُدرج حديثًا ({_CLASS_WORDS.get(m[2].lower(), m[2])})"),
    (r"(.+): no longer reported \(was (.+)\)", lambda m: f"{m[1]}: لم يعد مدرجًا (كان: {_CLASS_WORDS.get(m[2].lower(), m[2])})"),
    (r"(.+): class changed from (.+) to (.+)",
     lambda m: f"{m[1]}: تغيّر التصنيف من «{_CLASS_WORDS.get(m[2].lower(), m[2])}» إلى «{_CLASS_WORDS.get(m[3].lower(), m[3])}»"),
    (r"(.+): associated condition changed", lambda m: f"{m[1]}: تغيّر المرض المرتبط"),
    (r"(\S+) \((NM_[\d.]+|ENST[\d.]+)\), (?:exon (\S+) of (\d+)|intron only)", lambda m: f"{m[1]} ({m[2]})، " + (f"الإكسون {m[3]} من {m[4]}" if m[3] else "إنترون فقط")),
    (r"(\d+): (.+) and (\d+) more", lambda m: f"{m[1]}: {m[2]} و{m[3]} غيرها"),
    (r"(\S+): (\S+%) of (people|alleles) \((\d+) of (\d+)\)",
     lambda m: f"{m[1]}: {m[2]} من {'الأشخاص' if m[3] == 'people' else 'الأليلات'} ({m[4]} من {m[5]})"),
    (r"Analyses included: (.+) \(before: (.+)\)", lambda m: f"التحاليل المشمولة: {_analyses(m[1])} (سابقًا: {_analyses(m[2])})"),
    (r"(.+): version (\S+) \(before: (\S+)\)", lambda m: f"{m[1]}: الإصدار {m[2]} (سابقًا: {m[3]})"),
    (rf"({_TIME})", lambda m: _time(m[1])),
    (r"(.+) \((\S+; )?(Autosomal dominant|Autosomal recessive|X-linked|Mitochondrial)\)", lambda m: f"{m[1]} ({m[2] or ''}{_INHERITANCE[m[3]]})"),
    (r"(.+) → (.+) \(parent → child\)", lambda m: f"{m[2]}: أحد الوالدين هو {m[1]}"),
    (r"(Target|Genome) bases read (\d+)× or more \(%\)",
     lambda m: f"نسبة قواعد {'المنطقة المستهدفة' if m[1] == 'Target' else 'الجينوم'} المقروءة {m[2]}× أو أكثر (%)"),
    (rf"({'|'.join(_GATE)}) · (.+)", lambda m: f"{_GATE[m[1]]} · {m[2]}"),
    (r"(\S+) \(read depth (\d+)\)", lambda m: f"{m[1]} (عمق القراءة {m[2]})"),
    (r"(\d+) of (\d+) people in nearly all copies, (\d+) in a part of the copies \(gnomAD\)",
     lambda m: f"{m[1]} من {m[2]} شخصًا في جميع النسخ تقريبًا، و{m[3]} في جزء من النسخ (gnomAD)"),
    (r"Genes examined \((\d+)\):", lambda m: f"الجينات المفحوصة ({m[1]}):"),
    (r"Laboratory director: (.+)", lambda m: f"مدير المختبر: {m[1]}"),
    (rf"(.*?)Interpretation software: SIRALOOM · Report schema (\S+) · Report version (\d+) · Generated ({_TIME})",
     lambda m: f"{m[1]}برنامج التفسير: SIRALOOM · مخطط التقرير {m[2]} · إصدار التقرير {m[3]} · أُنشئ في {_time(m[4])}"),
)]

# Sentences that stand one after another in a paragraph.
SENTENCES = [(re.compile(p), a) for p, a in (
    (r"Genes and medicines: special advice for (\d+) medicine\(s\): ([^.]+)\.", r"الجينات والأدوية: نصيحة خاصة لعدد \1 من الأدوية: \2."),
    (r"Genes and medicines: no special advice for a medicine by the examined genes\.", "الجينات والأدوية: لا نصيحة خاصة لأي دواء بحسب الجينات المفحوصة."),
    (r"At least one gene has no certain result\.", "جين واحد على الأقل بلا نتيجة مؤكدة."),
    (r"Not examined: (.+)", r"لم يُفحص: \1"),
    (r"Only the genes named in this result were examined, and only the alleles that the method looks for; a rare allele can be missed and is then taken as normal\.", "فُحصت الجينات المذكورة في هذه النتيجة فقط، والأليلات التي تبحث عنها الطريقة فقط؛ قد يفوت أليل نادر فيُعد طبيعيًا."),
    (r"The advice depends on genes alone: other medicines \(some block these enzymes\), the kidneys, the liver, age and weight were not taken into account\.", "تعتمد النصيحة على الجينات وحدها: لم تُراعَ الأدوية الأخرى (بعضها يثبط هذه الإنزيمات) ولا الكلى ولا الكبد ولا العمر ولا الوزن."),
    (r"After a transplant of bone marrow or liver, blood does not show the genes that count\.", "بعد زرع نخاع العظم أو الكبد لا يُظهر الدم الجينات المؤثرة."),
    (r"(\d+) mobile element\(s\) without a genotype for this sample were not assessed\.", r"لم تُقيَّم \1 من العناصر المتنقلة التي لا نمط جيني لها في هذه العينة."),
    (r"The file names no mobile elements \(Alu, LINE-1, SVA\)\. The caller may not look for them, so they are not excluded\.", "لا يذكر الملف عناصر متنقلة (Alu وLINE-1 وSVA). ربما لا يبحث عنها برنامج الاستدعاء، لذلك لا تُستبعد."),
    (r"The number of copies is an average over all cells of the sample\.", "عدد النسخ متوسط لكل خلايا العينة."),
    (r"Different mixtures of cells can give the same average, and a change in a small part of the cells or only in another tissue is not found\.", "قد تعطي خلائط مختلفة من الخلايا المتوسط نفسه، ولا يُكتشف تغير في جزء صغير من الخلايا أو في نسيج آخر فقط."),
    (r"Triploidy, translocations and changes of a part of a chromosome are not found by this analysis\.", "لا يكتشف هذا التحليل تثلث الصيغة الصبغية ولا الانتقالات ولا تغيرات جزء من كروموسوم."),
    (r"(\d+) further result\(s\) about chromosomes are not part of this report\. The laboratory keeps them\.", r"\1 من النتائج الأخرى عن الكروموسومات ليست جزءًا من هذا التقرير. ويحتفظ بها المختبر."),
    (r"Only the genes named in this result were examined, and only the changes that the method looks for\.", "فُحصت الجينات المذكورة في هذه النتيجة فقط، والتغيرات التي تبحث عنها الطريقة فقط."),
    (r"Inversions, translocations and insertions often have their ends in repeated DNA, where short reads miss them; a result without a finding does not exclude them\.", "كثيرًا ما تقع أطراف الانقلابات والانتقالات والإدراجات في DNA مكرر لا تلتقطه القراءات القصيرة؛ لذلك لا تستبعدها نتيجة بلا اكتشاف."),
    (r"Effects on the control of nearby genes, fusions of genes and insertions outside coding exons were not assessed, except mobile elements near a coding exon\.", "لم تُقيَّم الآثار في تنظيم الجينات المجاورة ولا اندماج الجينات ولا الإدراجات خارج الإكسونات المشفرة، باستثناء العناصر المتنقلة القريبة من إكسون مشفر."),
    (r"(\d+) call\(s\) of the file were examined\.", r"عدد الاستدعاءات المفحوصة من الملف: \1."),
    (r"(\d+) rearrangement\(s\) that are common in the population were not assessed further\.", r"لم تُقيَّم \1 من إعادات الترتيب الشائعة لدى السكان."),
    (r"(\d+) rearrangement\(s\) that break no gene were not assessed further\.", r"لم تُقيَّم \1 من إعادات الترتيب التي لا تقطع جينًا."),
    (r"(\d+) rearrangement\(s\) with only one junction, in genes that ClinGen does not list for a loss of one copy, were not assessed further\.", r"لم تُقيَّم \1 من إعادات الترتيب ذات الوصلة الواحدة في جينات لا يدرجها ClinGen لفقد نسخة واحدة."),
    (r"(\d+) rearrangement\(s\) outside the selected gene panels were not assessed further\.", r"لم تُقيَّم \1 من إعادات الترتيب خارج لوحات الجينات المختارة."),
    (r"(\d+) rearrangement\(s\) that the caller marked as unreliable were not assessed\.", r"لم تُقيَّم \1 من إعادات الترتيب التي وسمها برنامج الاستدعاء بأنها غير موثوقة."),
    (r"(\d+) structural record\(s\) without a second end or of an unknown kind could not be read and were not assessed\.", r"تعذرت قراءة \1 من السجلات البنيوية بلا طرف ثانٍ أو من نوع غير معروف ولم تُقيَّم."),
    (r"(\d+) pair record\(s\) that can stand for a loss or a gain were not interpreted\.", r"لم تُفسَّر \1 من سجلات الأزواج التي قد تعني فقدًا أو زيادة."),
    (r"(\d+) record\(s\) of losses or gains were not interpreted here\.", r"لم تُفسَّر هنا \1 من سجلات الفقد أو الزيادة."),
    (r"Only the loci named in this report were examined\.", "فُحصت المواضع المذكورة في هذا التقرير فقط."),
    (r"Short reads cannot reach over a long repeat; its length is an estimate and has to be measured by another method\.", "لا تستطيع القراءات القصيرة تغطية تكرار طويل؛ فطوله تقديري ويجب قياسه بطريقة أخرى."),
    (r"Interruptions of the repeat, methylation and mosaic expansions were not assessed\.", "لم تُقيَّم انقطاعات التكرار ولا المثيلة ولا التمددات الفسيفسائية."),
    (r"A normal repeat length does not exclude another kind of variant in the same gene\.", "لا يستبعد طول التكرار الطبيعي نوعًا آخر من المتغيرات في الجين نفسه."),
    (r"(\d+) further locus/loci were examined and are not part of this report\. The laboratory keeps the result\.", r"فُحصت مواضع أخرى (\1) وليست جزءًا من هذا التقرير. يحتفظ المختبر بالنتيجة."),
    (r"A small variant inside SMN1 is not found by counting copies; about 5% of patients with spinal muscular atrophy have one\.", "لا يُكتشف متغير صغير داخل SMN1 بعدّ النسخ؛ ولدى نحو 5% من مرضى الضمور العضلي الشوكي متغير كهذا."),
    (r"Two SMN1 copies on one chromosome \(silent carrier\) can look like a normal result\.", "قد تبدو نسختان من SMN1 على كروموسوم واحد (حامل صامت) كنتيجة طبيعية."),
    (r"Rare deletions of the alpha-globin genes, deletions of their regulatory region and variants that the method does not examine are not excluded\.", "لا تُستبعد عمليات الحذف النادرة في جينات ألفا غلوبين أو في منطقتها التنظيمية أو المتغيرات التي لا تفحصها الطريقة."),
    (r"Mitochondrial variants below a level of (\S+) were assessed only when ClinVar lists them as disease-causing\.", r"قُيّمت متغيرات الميتوكوندريا التي تقل نسبتها عن \1 فقط عندما يدرجها ClinVar كمسببة للمرض."),
    (r"(\d+) mitochondrial variant\(s\) that are common in the population were not assessed further\.", r"لم تُقيَّم \1 من متغيرات الميتوكوندريا لأنها شائعة في السكان."),
    (r"(\d+) mitochondrial variant\(s\) outside the genes were not assessed further\.", r"لم تُقيَّم \1 من متغيرات الميتوكوندريا لأنها خارج الجينات."),
    (r"(\d+) mitochondrial variant\(s\) that do not change the protein were not assessed further\.", r"لم تُقيَّم \1 من متغيرات الميتوكوندريا لأنها لا تغيّر البروتين."),
    (r"(\d+) mitochondrial variant\(s\) below this level were not assessed further\.", r"لم تُقيَّم \1 من متغيرات الميتوكوندريا لأن نسبتها أقل من هذا الحد."),
    (r"(\d+) mitochondrial variant\(s\) that the caller marked as doubtful were not assessed further\.", r"لم تُقيَّم \1 من متغيرات الميتوكوندريا لأن برنامج الاستدعاء وسمها بأنها مشكوك فيها."),
    (r"(\d+) mitochondrial record\(s\) could not be read \(large deletions, or another reference sequence\) and were not assessed\.", r"تعذرت قراءة \1 من سجلات الميتوكوندريا (حذف كبير أو تسلسل مرجعي آخر) ولم تُقيَّم."),
    (r"SIRALOOM starts from the mitochondrial calls in the VCF\.", r"يبدأ SIRALOOM من استدعاءات الميتوكوندريا في ملف VCF."),
    (r"Large deletions and duplications of mitochondrial DNA were not analyzed, and mitochondrial disease can also be caused by genes of the cell nucleus\.", r"لم تُحلَّل عمليات الحذف والتضاعف الكبيرة في DNA الميتوكوندريا، وقد تسبب جينات نواة الخلية أيضًا أمراض الميتوكوندريا."),
    (r"The level applies to the tissue examined; in blood it can be lower than in the affected tissue or not detectable\.", r"تخص النسبة النسيج المفحوص؛ وقد تكون في الدم أقل منها في النسيج المصاب أو غير قابلة للكشف."),
    (r"At low levels, copies of mitochondrial DNA in the cell nucleus can look like a variant\.", r"عند النسب المنخفضة قد تبدو نسخ DNA الميتوكوندريا الموجودة في نواة الخلية كأنها متغير."),
    (r"The haplogroup of the patient was not determined\.", r"لم تُحدَّد المجموعة الفردانية للمريض."),
    (r"(\d+) copy-number call\(s\) that are common in the population were not assessed further\.", r"لم تُقيَّم \1 من استدعاءات عدد النسخ لأنها شائعة في السكان."),
    (r"(\d+) copy-number call\(s\) without an exon or a region known for dosage effects were not assessed further\.", r"لم تُقيَّم \1 من استدعاءات عدد النسخ لأنها لا تشمل إكسونًا ولا منطقة معروفة بتأثير الجرعة."),
    (r"(\d+) copy-number call\(s\) outside the selected gene panels were not assessed\.", r"لم تُقيَّم \1 من استدعاءات عدد النسخ لأنها خارج لوحات الجينات المختارة."),
    (r"(\d+) copy-number call\(s\) that the caller marked as unreliable were not assessed\.", r"لم تُقيَّم \1 من استدعاءات عدد النسخ لأن برنامج الاستدعاء وسمها بأنها غير موثوقة."),
    (r"(\d+) copy-number record\(s\) could not be read \(no end, or not clear whether loss or gain\) and were not assessed\.", r"تعذرت قراءة \1 من سجلات عدد النسخ (دون نهاية أو غير واضح هل هي فقد أم زيادة) ولم تُقيَّم."),
    (r"(\d+) structural record\(s\) of other kinds \(for example inversions\) were not interpreted\.", r"لم تُفسَّر \1 من السجلات البنيوية من أنواع أخرى (مثل الانقلابات)."),
    (r"SIRALOOM starts from the copy-number calls in the VCF and does not detect copy-number changes itself\.", "يبدأ SIRALOOM من استدعاءات عدد النسخ في ملف VCF ولا يكتشف تغيرات عدد النسخ بنفسه."),
    (r"A change the caller missed or filtered is not in this report\.", "أي تغير فات برنامج الاستدعاء أو استبعده غير موجود في هذا التقرير."),
    (r"The limits of a call are uncertain, by exome sequencing up to the next examined exon\.", "حدود الاستدعاء غير مؤكدة، وفي تسلسل الإكسوم حتى الإكسون المفحوص التالي."),
    (r"The place and orientation of an additional copy are not known\.", "موضع النسخة الإضافية واتجاهها غير معروفين."),
    (r"Balanced rearrangements, mosaic changes and changes in genes that exist more than once in the genome can be missed\.", "قد تفوت إعادات الترتيب المتوازنة والتغيرات الفسيفسائية والتغيرات في جينات توجد أكثر من مرة في الجينوم."),
    (r"Kinds of variants analyzed for this report: ([^.]+)\.", lambda m: f"أنواع المتغيرات التي حُللت لهذا التقرير: {_kinds(m[1])}."),
    (r"Not analyzed, which does not mean that they are absent: ([^.]+)\.",
     lambda m: f"أنواع لم تُحلَّل، ولا يعني ذلك غيابها: {_kinds(m[1])}."),
    (r"Only small variants \(SNV and indel\) were analyzed\. Copy number changes, structural variants, mitochondrial variants and repeat expansions were not analyzed, and this report does not exclude them\.",
     "حُلّلت المتغيرات الصغيرة فقط (SNV وindel). ولم تُحلَّل تغيرات عدد النسخ والمتغيرات البنيوية ومتغيرات الميتوكوندريا وتمدد التكرارات، ولا يستبعد هذا التقرير وجودها."),
    (r"The coverage of each gene was not available for this report\.", "لم تتوفر تغطية كل جين لهذا التقرير."),
    (r"SIRALOOM starts from VCF and does not perform primary sequencing, alignment, or variant calling\.",
     "يبدأ SIRALOOM من ملف VCF ولا يجري التسلسل أو المحاذاة أو استدعاء المتغيرات."),
    (r"CNV, structural variant, mitochondrial, and repeat-expansion classes are outside this product's scope and are not analyzed or excluded as absent\.",
     "تغيرات عدد النسخ والمتغيرات البنيوية ومتغيرات الميتوكوندريا وتمدد التكرارات خارج نطاق المنتج؛ لم تُحلَّل ولا يعني ذلك غيابها."),
    (r"Parts of some genes exist more than once in the genome \(for example PMS2, SMN1, GBA1, CYP21A2 and STRC\); short-read sequencing can miss or misplace variants there\.",
     "توجد أجزاء من بعض الجينات أكثر من مرة في الجينوم (مثل PMS2 وSMN1 وGBA1 وCYP21A2 وSTRC)؛ وقد يفوّت التسلسل قصير القراءة متغيرات فيها أو ينسبها إلى موضع خاطئ."),
    (r"This position also exists elsewhere in the genome \(a gene copy or pseudogene\), where short-read sequencing can place reads wrongly\.",
     "يوجد هذا الموضع أيضًا في مكان آخر من الجينوم (نسخة من الجين أو جين كاذب)، وقد يضع التسلسل قصير القراءة القراءات فيه في غير مكانها."),
    (r"Variants outside the coding regions and splice sites were assessed only when a splicing prediction or ClinVar points to them; other regulatory, untranslated and deep intronic variants can be missed\.",
     "قُيّمت المتغيرات الواقعة خارج المناطق المشفرة ومواقع التضفير فقط عندما يشير إليها توقع التضفير أو ClinVar؛ وقد تفوت متغيرات أخرى تنظيمية أو في المناطق غير المترجمة أو عميقة داخل الإنترونات."),
    (r"GVCF reference-confidence blocks and telomere coordinate sentinels are not clinical findings\.",
     "كتل الثقة المرجعية في GVCF وعلامات أطراف الكروموسومات ليست نتائج سريرية."),
    (r"Unresolved sample genotype encodings that could affect an SNV/INDEL call remain subject to the normal review gate\.",
     "تخضع ترميزات النمط الجيني غير المحسومة التي قد تؤثر في متغير SNV/INDEL لبوابة المراجعة المعتادة."),
    (r"Clinical use requires validation of the deployed product/workflow, qualified review, and applicable quality/regulatory controls\.",
     "يتطلب الاستخدام السريري التحقق من المنتج وسير العمل المستخدمين، ومراجعة مؤهلة، وضوابط الجودة والأنظمة المعمول بها."),
    (r"(\d+) further rare variant\(s\) that could affect a gene were considered by the reviewer and are not reported, because they did not fit the patient or the evidence was not sufficient\. They were not given a formal class; the laboratory keeps the list\.",
     r"نظر المراجع في متغيرات نادرة أخرى عددها \1 قد تؤثر في جين ولم تُدرج لأنها لا تلائم المريض أو لأن الأدلة غير كافية. لم يُعطَ لها تصنيف رسمي؛ ويحتفظ المختبر بالقائمة."),
        (r"ClinVar lists (\d+) of them as pathogenic or likely pathogenic, for example one copy of a recessive gene; each was decided on its own\.", r"يصنّف ClinVar \1 منها على أنها ممرضة أو مرجّحة الإمراض، مثل نسخة واحدة من جين متنحٍّ؛ وقد اتُّخذ القرار في كل منها على حدة."),
    (r"(\d+) record\(s\) of the delivered VCF break the VCF specification or disagree with the reference sequence and could not be read; they were set aside, not interpreted, and are listed with their reasons in the analysis record\. A variant in such a record is not assessed by this report\.",
     r"تعذرت قراءة سجلات عددها \1 في ملف VCF لأنها تخالف مواصفة VCF أو لا تتفق مع التسلسل المرجعي؛ وُضعت جانبًا ولم تُفسَّر، وهي مدرجة مع أسبابها في سجل التحليل. لا يقيّم هذا التقرير أي متغير في هذه السجلات."),
    (r"(\d+) record\(s\) on sequences outside the primary assembly \(alternate loci, unplaced scaffolds, decoys, HLA or viral sequences\) were listed and not interpreted\.",
     r"توجد سجلات عددها \1 على تسلسلات خارج التجميع الأساسي (مواقع بديلة أو أجزاء غير موضوعة أو تسلسلات خادعة أو HLA أو فيروسية)؛ أُدرجت في القائمة ولم تُفسَّر."),
    (r"The computational predictor\(s\) (.+?) did not return scores for most variants in this analysis \(the installation's predictor check failed\)\. Computational criteria \(PP3/BP4\) for unscored variants were not applied automatically and were left to the reviewer\.",
     r"لم تُعطِ أدوات التنبؤ الحاسوبي \1 درجات لمعظم المتغيرات في هذا التحليل (فشل فحص هذه الأدوات في هذا التثبيت). لم تُطبَّق المعايير الحاسوبية (PP3/BP4) آليًا على المتغيرات التي لا درجة لها، وتُركت للمراجع."),
    (r"(\d+) record\(s\) could not be annotated by the annotation tool \(reasons are listed in the analysis record\) and were not interpreted\.",
     r"تعذر على برنامج التعليق معالجة سجلات عددها \1 (الأسباب مدرجة في سجل التحليل)، ولم تُفسَّر."),
    (r"For (\d+) variant\(s\) the population frequency source record could not be read; their frequency is treated as unknown \(not absent\) and frequency-based criteria were left to the reviewer\.",
     r"تعذرت قراءة سجل التكرار السكاني لمتغيرات عددها \1؛ يُعامل تكرارها على أنه غير معروف (وليس غائبًا)، وتُركت المعايير المعتمدة على التكرار للمراجع."),
    (r"The file also holds (.+?); these are outside this SNV/indel interpretation and were not interpreted\.( Laboratory statement:)?",
     lambda m: f"يحتوي الملف أيضًا على {_records(m[1])}؛ وهي خارج نطاق تفسير متغيرات SNV/indel هذا ولم تُفسَّر."
               + (" بيان المختبر:" if m[2] else "")),
    (r"The variant file was made with the older genome version GRCh37 and moved to GRCh38 before the analysis: (\d+) of (\d+) records were moved, (\d+) could not be moved with certainty and were not interpreted\. A difference to GRCh38 at a position where the patient has the old reference base on both copies is not visible in such a file\.",
     r"أُنشئ ملف المتغيرات بإصدار الجينوم الأقدم GRCh37 ونُقل إلى GRCh38 قبل التحليل: نُقل \1 من \2 سجل، وتعذّر نقل \3 بيقين فلم تُفسَّر. لا يظهر في مثل هذا الملف اختلاف عن GRCh38 في موضع يحمل فيه المريض القاعدة المرجعية القديمة على النسختين."),
    (r"Per-gene coverage was not provided to SIRALOOM; coverage limitations must be assessed from the laboratory's own QC\.",
     "لم تُقدَّم إلى SIRALOOM تغطية كل جين؛ يجب تقييم قيود التغطية من ضوابط الجودة في المختبر."),
    (r"Genes below the coverage threshold \((\S+?)%\): ([^:]+?)\.(?= |$)", r"جينات تغطيتها أقل من الحد (\1%): \2."),
    (r"No coverage reported for: ([^:]+?)\.(?= |$)", r"لا توجد تغطية مسجلة للجينات: \1."),
    (r"All genes in scope met the coverage threshold\.", "استوفت جميع الجينات ضمن النطاق حد التغطية."),
)]


@lru_cache(maxsize=1)
def _shared() -> tuple[list[tuple[re.Pattern, str]], dict[str, str]]:
    """The sentences and words of the screens (exported by frontend/scripts/export-server-text.mjs)."""
    data = json.loads((Path(__file__).parent / "server_text_ar.json").read_text(encoding="utf-8"))
    return [(re.compile(p, re.S), arabic) for p, arabic in data["rules"]], data["words"]


def _word(text: str) -> str | None:
    """'Not met' → its Arabic. Only this spelling: MET in capitals is a gene."""
    if text != text[:1].upper() + text[1:].lower():
        return None
    return _shared()[1].get(text.upper().replace(" ", "_"))


def _by_rule(text: str) -> str | None:
    for pattern, arabic in _shared()[0]:
        match = pattern.match(text)
        if match:
            result = re.sub(r"\{(\d)\}", lambda m: translate(match[int(m[1])] or ""), arabic)
            return re.sub(r"\$(\d)", lambda m: match[int(m[1])] or "", result).strip()
    return None


# Reports and texts stored before December 2026 were written in British spelling.
_OLD_SPELLING = [(re.compile(rf"\b(?:{old})", re.IGNORECASE), new) for old, new in (
    (r"analys(ed|ing|e)\b", r"analyz\1"), (r"cancell(ed|ing)", r"cancel\1"), ("licence", "license"), ("neighbour", "neighbor"),
    ("(normal|priorit|organ|author|harmon)isation", r"\1ization"), ("(priorit|recogn|author)ised", r"\1ized"), ("labelled", "labeled"),
    ("judgement", "judgment"), ("catalogue", "catalog"), ("artefact", "artifact"))]


def one_spelling(text: str) -> str:
    for old, new in _OLD_SPELLING:
        text = old.sub(lambda m, new=new, old=old: m[0] if m[0].isupper() else
                       (lambda word: word[0].upper() + word[1:] if m[0][0].isupper() else word)(old.sub(new, m[0].lower())), text)
    return text


def translate(text: str) -> str:
    """Arabic for a text SIRALOOM wrote itself; any other text unchanged."""
    plain = one_spelling(" ".join(text.split()))
    if not plain:
        return text
    if plain in TEXTS:
        return TEXTS[plain]
    for pattern, build in PATTERNS:
        match = pattern.match(plain)
        if match:
            return build(match)
    found = _by_rule(plain) or _word(plain)
    if found:
        return found
    if plain.endswith(".") and (found := _by_rule(plain[:-1])):   # the screens write these sentences without the last point
        return f"{found}."
    for pattern, arabic in SENTENCES:
        plain = pattern.sub(arabic, plain)
    return plain


_ARABIC = re.compile(r"[\u0600-\u06ff]")
_SIGNED = re.compile(r"(?<![\w.:])(?:[+\-≥≤=]|&[lg]t;) ?\d[\d./+\-]*\d|(?<![\w.:])(?:[+\-≥≤=]|&[lg]t;) ?\d")
_LATIN_GROUP = re.compile(r"\(([A-Za-z][^()\u0600-\u06ff]*[A-Za-z0-9])\)")
# "GDF5 (91.2% ≥20x)" and "OMIM:605039" are read as one piece.
_GENE_VALUE = re.compile(r"\b[A-Z][A-Za-z0-9-]* \(\d[^()\u0600-\u06ff]*\)|\b(?:OMIM|MONDO|HP|ORPHA):\d+")
_VERSION = re.compile(r"^(.+) \(version (.+)\)$")
_NODE = re.compile(r">([^<]+)<")


_SPECIMEN = re.compile(r"^(.+ · )(Whole blood|Blood|Saliva|Buccal|Tissue)$")


def _list(text: str) -> str:
    """"Contamination (%), Duplicate reads (%) (×2)": each name of a list, when every one of them is known."""
    parts = [re.fullmatch(r"(.+?)( \(×\d+\))?", part) for part in text.split(", ")]
    names = [translate(m[1]) if m else "" for m in parts]
    if (len(parts) > 1 or (parts[0] and parts[0][2])) and all(_ARABIC.search(n) for n in names):
        return "، ".join(n + (m[2] or "") for n, m in zip(names, parts))
    return translate(text)


# The PDF program fills a grid from the left whatever the direction of the page: the patient's name belongs on the right.
_GRID = "".join(f".grid>div:nth-child({n}){{grid-row:{(n + 1) // 2};grid-column:{2 if n % 2 else 1}}}" for n in range(1, 13))


def arabic_page(page: str) -> str:
    """The report page with its own wording in Arabic. Latin values keep their left-to-right order (c.1210C>T, ≥ 80)."""
    head, body = page.split("</head>", 1)

    def node(match: re.Match) -> str:
        raw = match[1]
        if not raw.strip():
            return match[0]
        text = _SPECIMEN.sub(lambda m: m[1] + translate(m[2]), _list(html.unescape(raw)).strip())
        before, after = raw[: len(raw) - len(raw.lstrip())], raw[len(raw.rstrip()):]
        shown = html.escape(text.strip())
        if _ARABIC.search(shown):
            # A sign stays in front of its number: +7/-21, not 21-/7+.
            # A Latin group keeps its brackets around it, also when it is broken over two lines.
            shown = _GENE_VALUE.sub(lambda m: f"<bdi dir='ltr' style='white-space:nowrap'>{m[0]}</bdi>", shown)
            shown = _LATIN_GROUP.sub(lambda m: f"(<bdi dir='ltr'>{m[1]}</bdi>)", shown)
            shown = _SIGNED.sub(lambda m: f"<bdi dir='ltr'>{m[0]}</bdi>", shown)
        elif re.search(r"[A-Za-z0-9]", shown):
            version = _VERSION.match(shown)
            # A dot or colon at an end separates this value from the next one; it is not part of the value.
            start, value, end = re.fullmatch(r"((?:· ?)?)(.*?)((?: ·|:)?)", shown, re.S).groups()
            shown = (f"<bdi dir='ltr'>{version[1]}</bdi> (الإصدار <bdi dir='ltr'>{version[2]}</bdi>)" if version
                     else f"{start}<bdi dir='ltr'>{value}</bdi>{end}")
        return f">{before}{shown}{after}<"

    head = head.replace("text-align:left", "text-align:right").replace("border-left:3px", "border-right:3px")
    head = head.replace("</style>", _GRID + "</style>", 1)
    return head + "</head>" + _NODE.sub(node, body)
