"use client";

import Link from "next/link";
import { SiteShell } from "../../../components/site-shell";
import { useLanguage } from "../../../lib/i18n";

export default function Pricing() {
  const { t, language } = useLanguage();
  const isArabic = language === "ar";

  const plans = isArabic
    ? [
        {
          number: "01",
          name: "أساسي",
          monthly: "$499",
          regular: "$998",
          annual: "$4,990",
          audience: "للمختبرات التشخيصية الصغيرة",
          limits: ["مختبر واحد", "حتى 5 مستخدمين", "50 تحليلاً شهرياً"],
          features: [
            "إدارة المؤسسة والمستخدمين والصلاحيات",
            "إنشاء الحالات وإدارة ملفات VCF",
            "سير عمل تفسير SNV وindel",
            "مراجعة الأدلة والمراجعة البشرية واعتماد التقارير",
            "طلبات إعادة التحليل وتتبع دورة حياتها",
            "سجلات التدقيق وتتبع المصدر",
            "الربط بنظام المختبر LIMS (HL7 وFHIR)",
            "دعم قياسي عبر البريد الإلكتروني",
          ],
        },
        {
          number: "02",
          name: "احترافي",
          monthly: "$999",
          regular: "$1,998",
          annual: "$9,990",
          audience: "للمختبرات التشخيصية النامية",
          limits: ["مختبر واحد", "حتى 10 مستخدمين", "150 تحليلاً شهرياً"],
          features: [
            "البرنامج نفسه كما في الخطة الأساسية وبكل الوظائف",
            "عدد أكبر من حسابات الموظفين والتحاليل",
            "دعم ذو أولوية",
          ],
          featured: true,
        },
        {
          number: "03",
          name: "متقدم",
          monthly: "$1,799",
          regular: "$3,598",
          annual: "$17,990",
          audience: "للمختبرات ذات أحجام العمل الكبيرة",
          limits: ["مختبر واحد", "حتى 20 مستخدماً", "400 تحليل شهرياً"],
          features: [
            "البرنامج نفسه كما في الخطة الأساسية وبكل الوظائف",
            "أكبر عدد من حسابات الموظفين والتحاليل",
            "دعم فني موسع",
          ],
        },
      ]
    : [
        {
          number: "01",
          name: "Essential",
          monthly: "$499",
          regular: "$998",
          annual: "$4,990",
          audience: "For small diagnostic laboratories",
          limits: ["1 laboratory", "Up to 5 users", "50 analyses/month"],
          features: [
            "Organization, user and access management",
            "Case creation and VCF case management",
            "SNV and indel interpretation workflow",
            "Evidence review, human review and controlled report sign-out",
            "Reanalysis request and lifecycle tracking",
            "Audit history and provenance",
            "Connection to a LIMS (HL7, FHIR)",
            "Standard email support",
          ],
        },
        {
          number: "02",
          name: "Professional",
          monthly: "$999",
          regular: "$1,998",
          annual: "$9,990",
          audience: "For growing diagnostic laboratories",
          limits: ["1 laboratory", "Up to 10 users", "150 analyses/month"],
          features: [
            "The same software as Essential, with all functions",
            "More staff accounts and analyses",
            "Priority support",
          ],
          featured: true,
        },
        {
          number: "03",
          name: "Advanced",
          monthly: "$1,799",
          regular: "$3,598",
          annual: "$17,990",
          audience: "For higher-throughput laboratories",
          limits: ["1 laboratory", "Up to 20 users", "400 analyses/month"],
          features: [
            "The same software as Essential, with all functions",
            "The most staff accounts and analyses",
            "Extended technical support",
          ],
        },
      ];

  const copy = isArabic
    ? {
        eyebrow: "الأسعار",
        title: "خطط تنمو مع مختبرك",
        lead: "تشمل كل خطة البرنامج كاملًا. اختر حسب عدد المستخدمين والتحاليل.",
        monthly: "شهرياً",
        annual: "سنوياً",
        launch: "سعر الإطلاق. السعر العادي لاحقاً: {price} شهرياً",
        annualNote: "تتوفر الرخص لشهر أو 3 أشهر أو 6 أشهر أو سنة. السعر السنوي يعادل دفع 10 أشهر. هل تحتاجون إلى أعداد أخرى؟ اطلبوا خطة مخصصة بعدد الحسابات والتحاليل والأشهر الذي يناسبكم.",
        limits: "حدود الخطة",
        enterprise: "المؤسسات وشبكات المختبرات",
        enterpriseBody: "ترخيص سنوي مخصص للمؤسسات متعددة المواقع، مع نطاق مستخدمين وحالات مخصص، ونشر محلي أو سحابة خاصة، وتكاملات ودعم وفق اتفاقية.",
        quote: "اطلب عرض سعر",
        contact: "تواصل مع المبيعات",
        deployment: "بنيتك التحتية وبرنامجنا، معًا.",
        customer: "يوفر المختبر ويدير",
        customerItems: ["الخوادم والمعالج والذاكرة وموارد الحوسبة", "التخزين والنسخ الاحتياطي", "نظام التشغيل وبيئة الحاويات والشبكة", "استدعاء المتغيرات من القراءات الخام (FASTQ وBAM)", "تراخيص قواعد البيانات الخارجية عند الحاجة"],
        vendor: "توفر SIRALOOM",
        vendorItems: ["ترخيص البرنامج ومكونات سير العمل المدعومة", "إدارة المؤسسات والمستخدمين والصلاحيات والحالات", "استقبال VCF وتفسير المتغيرات وإدارة الأدلة", "المراجعة البشرية والتقارير والاعتماد وسجلات التدقيق", "إدارة إعادة التحليل والتحديثات والدعم حسب الخطة"],
        usage: "ما الذي يُحتسب تحليلاً؟",
        usageBody: "كل تحليل يبدأ يُحتسب تحليلاً واحداً، بما في ذلك التحليل الثاني أو إعادة التحليل للمريض نفسه. والحالة العائلية التي تُحلَّل معاً تُحتسب تحليلاً واحداً. ولا يُحتسب التحليل الذي فشل أو مُنع أو أُلغي. ومع الدفع السنوي تحصل على تحاليل السنة كلها دفعة واحدة.",
        addOn: "التحاليل الإضافية",
        addOnBody: "10 دولارات لكل تحليل، تُضاف إلى فترة الترخيص الحالية.",
        implementation: "خدمات التنفيذ الاختيارية",
        implementationBody: "مساعدة التثبيت القياسي تبدأ من $750. التثبيت المتقدم والتهيئة يبدأان من $1,500. تنفيذ المؤسسات ومتعددة المواقع حسب عرض سعر.",
        note: "الأسعار بالدولار الأمريكي قبل الضرائب. وتسري اتفاقية الترخيص.",
        contactLine: "للاستفسارات وعروض المؤسسات: ",
      }
    : {
        eyebrow: "Pricing",
        title: "Plans that grow with your laboratory.",
        lead: "Every plan includes the complete software. Choose by the number of users and analyses.",
        monthly: "Monthly",
        annual: "Annual",
        launch: "Launch price. {price} per month after the launch period",
        annualNote: "Licenses are available for 1 month, 3 months, 6 months or 1 year. An annual license costs the same as 10 months. Custom plans are available for other numbers of users, analyses or months.",
        limits: "Plan limits",
        enterprise: "Enterprise and laboratory networks",
        enterpriseBody: "Custom annual licensing for multi-site organizations, with negotiated user and case allowances, on-premises or customer-managed private-cloud deployment, integrations and support agreements.",
        quote: "Request a quotation",
        contact: "Contact sales",
        deployment: "Your infrastructure and our software, working together.",
        customer: "The laboratory provides and manages",
        customerItems: ["Servers, CPU, memory and compute capacity", "Storage and backups", "Operating system, container runtime and network", "Variant calling from raw reads (FASTQ, BAM)", "Third-party database licenses, where required"],
        vendor: "SIRALOOM provides",
        vendorItems: ["Software license and supported workflow components", "Organization, user, access and case management", "VCF intake, variant interpretation and evidence management", "Human review, reports, sign-out and audit history", "Reanalysis lifecycle, software updates and plan-based support"],
        usage: "What counts as an analysis?",
        usageBody: "Each started analysis or reanalysis counts as one, and a family analyzed together counts as one. Failed, blocked and canceled analyses are free. Annual licenses include the whole year's analyses from the first day.",
        addOn: "Additional analyses",
        addOnBody: "$10 per analysis, added to your current license period.",
        implementation: "Implementation services",
        implementationBody: "Standard installation assistance from $750. Advanced installation and configuration from $1,500. Enterprise and multi-site implementation by quotation.",
        note: "Prices in USD, before taxes. The license agreement applies.",
        contactLine: "For questions and enterprise quotations: ",
      };

  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">{copy.eyebrow}</p>
          <h1>{copy.title}</h1>
          <p className="lede">{copy.lead}</p>
        </div></section>

        <section className="section" style={{ paddingTop: 56 }}><div className="sl-wrap">
          <div className="price-grid">
            <article className="price-card">
              <span className="num">00</span>
              <h3>{t("public.pricing.trialTitle")}</h3>
              <p className="price-aud">{t("public.pricing.trialBody")}</p>
              <ul className="price-limits"><li>{t("get.trial")}</li></ul>
              <Link className="btn btn-quiet" href="/get-siraloom">{t("public.pricing.trialCta")}</Link>
            </article>
            {plans.map((plan) => (
              <article className={plan.featured ? "price-card featured" : "price-card"} key={plan.number}>
                <span className="num">{plan.number}</span>
                <h3>{plan.name}</h3>
                <p className="price-aud">{plan.audience}</p>
                <p className="price-amount"><strong>{plan.monthly}</strong> <span>/ {copy.monthly}</span></p>
                <p className="price-annual">{copy.launch.replace("{price}", plan.regular)}</p>
                <p className="price-annual">{plan.annual} / {copy.annual}</p>
                <ul className="price-limits">{plan.limits.map((item) => <li key={item}>{item}</li>)}</ul>
                <ul className="price-features">{plan.features.map((item) => <li key={item}>{item}</li>)}</ul>
                <Link className={plan.featured ? "btn btn-primary" : "btn btn-quiet"} href="/contact">{copy.contact}</Link>
              </article>
            ))}
          </div>
          <p className="price-note">{copy.annualNote}</p>
        </div></section>

        <section className="section"><div className="sl-wrap">
          <div className="section-head"><h2>{copy.deployment}</h2></div>
          <div className="price-split">
            <div><h3>{copy.customer}</h3><ul className="price-features">{copy.customerItems.map((item) => <li key={item}>{item}</li>)}</ul></div>
            <div><h3>{copy.vendor}</h3><ul className="price-features">{copy.vendorItems.map((item) => <li key={item}>{item}</li>)}</ul></div>
          </div>
        </div></section>

        <section className="section"><div className="sl-wrap">
          <div className="list-rows">
            <div><strong>{copy.usage}</strong><p className="body">{copy.usageBody}</p></div>
            <div><strong>{copy.addOn}</strong><p className="body">{copy.addOnBody}</p></div>
            <div><strong>{copy.implementation}</strong><p className="body">{copy.implementationBody}</p></div>
          </div>
          <p className="price-note" style={{ marginTop: 32 }}>{copy.note}</p>
        </div></section>

        <section className="section" style={{ borderTop: 0, paddingTop: 24 }}><div className="sl-wrap">
          <div className="band"><div><h2>{copy.enterprise}</h2><p className="band-body">{copy.enterpriseBody}</p></div><Link className="btn btn-primary btn-lg" href="/contact">{copy.quote}</Link></div>
        </div></section>
      </main>
    </SiteShell>
  );
}
