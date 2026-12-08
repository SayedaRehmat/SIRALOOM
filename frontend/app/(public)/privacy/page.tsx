"use client";
import Link from "next/link";
import { LegalPage } from "../../../components/legal-page";

const MAIL = <a href="mailto:siralooms@gmail.com">siralooms@gmail.com</a>;
const PADDLE = (text: string) => <a href="https://www.paddle.com/legal/privacy" target="_blank" rel="noreferrer">{text}</a>;

export default function Privacy() {
  return (
    <LegalPage
      title={{ en: "Privacy Policy", ar: "سياسة الخصوصية" }}
      effective={{ en: "Effective 11 November 2026", ar: "سارية اعتباراً من 11 نوفمبر 2026" }}
      sections={[
        { heading: { en: "Information handled by SIRALOOM", ar: "المعلومات التي تعالجها SIRALOOM" }, body: [
          { en: "Depending on your use and deployment, SIRALOOM may process account and organisation details, user and access records, support communications, and technical activity logs. The platform may also process files and records submitted by a laboratory, including VCF files, genomic and clinical information, case records, evidence assessments and reports. Such information may include sensitive personal or health data.",
            ar: "بحسب الاستخدام ونمط النشر، قد تعالج SIRALOOM بيانات الحساب والمؤسسة وسجلات المستخدمين والوصول ومراسلات الدعم وسجلات النشاط التقني. وقد تعالج المنصة أيضاً الملفات والسجلات التي يرسلها المختبر، بما فيها ملفات VCF والمعلومات الجينومية والسريرية وسجلات الحالات وتقييمات الأدلة والتقارير. وقد تتضمن هذه المعلومات بيانات شخصية أو صحية حساسة." },
        ] },
        { heading: { en: "How information is used", ar: "كيفية استخدام المعلومات" }, body: [
          { en: "Information is used to provide and operate the software, manage accounts and permissions, support laboratory workflows, maintain security and auditability, respond to support requests, and meet applicable legal obligations.",
            ar: "تُستخدم المعلومات لتقديم البرنامج وتشغيله وإدارة الحسابات والصلاحيات ودعم سير العمل المخبري والحفاظ على الأمن وقابلية التدقيق والرد على طلبات الدعم والوفاء بالالتزامات القانونية المعمول بها." },
        ] },
        { heading: { en: "Laboratory and customer responsibilities", ar: "مسؤوليات المختبر والعميل" }, body: [
          { en: "The organisation using SIRALOOM is responsible for having the necessary legal basis and permissions to submit personal, genomic or clinical data, and for deciding who may access it. Users should not upload information they are not authorised to share.",
            ar: "تتحمل المؤسسة التي تستخدم SIRALOOM مسؤولية توفر الأساس القانوني والأذونات اللازمة لإرسال البيانات الشخصية أو الجينومية أو السريرية، وتحديد من يحق له الوصول إليها. ولا ينبغي للمستخدمين رفع معلومات غير مخولين بمشاركتها." },
          { en: "In a customer-managed deployment, the organisation is responsible for its own hosting environment, infrastructure access, backups and operational controls. Data handling in hosted deployments depends on the service arrangement and applicable agreements.",
            ar: "في النشر الذي يديره العميل، تكون المؤسسة مسؤولة عن بيئة الاستضافة والوصول إلى البنية التحتية والنسخ الاحتياطي وضوابط التشغيل. وتعتمد معالجة البيانات في عمليات النشر المستضافة على ترتيبات الخدمة والاتفاقيات المعمول بها." },
        ] },
        { heading: { en: "Service providers and payments", ar: "مزودو الخدمات والمدفوعات" }, body: [
          { en: <>SIRALOOM may use service providers needed to operate and support the service, subject to the applicable arrangements. Payments made through SIRALOOM checkout are processed by Paddle as Merchant of Record. Paddle handles payment information under its own {PADDLE("Privacy Policy")}. Do not send full payment-card details to SIRALOOM by email.</>,
            ar: <>قد تستعين SIRALOOM بمزودي خدمات لازمين لتشغيل الخدمة ودعمها، وفق الترتيبات المعمول بها. وتعالج Paddle المدفوعات التي تتم عبر صفحة الدفع في SIRALOOM بصفتها التاجر المسجل، وفق {PADDLE("سياسة الخصوصية")} الخاصة بها. لا ترسل بيانات بطاقة الدفع كاملة إلى SIRALOOM عبر البريد الإلكتروني.</> },
        ] },
        { heading: { en: "Retention and privacy enquiries", ar: "الاحتفاظ بالبيانات واستفسارات الخصوصية" }, body: [
          { en: <>Retention and deletion depend on the deployment, customer configuration, applicable agreement and legal requirements. Organisations should contact their SIRALOOM administrator about access to or removal of laboratory records. For privacy questions, contact {MAIL}.</>,
            ar: <>يعتمد الاحتفاظ بالبيانات وحذفها على نمط النشر وإعدادات العميل والاتفاقية المعمول بها والمتطلبات القانونية. وعلى المؤسسات التواصل مع مسؤول SIRALOOM لديها بشأن الوصول إلى سجلات المختبر أو حذفها. ولاستفسارات الخصوصية تواصل عبر {MAIL}.</> },
        ] },
      ]}
      footer={{ en: <>See our <Link href="/terms">Terms of Service</Link> and <Link href="/refund-policy">Refund Policy</Link>.</>,
        ar: <>راجع <Link href="/terms">شروط الخدمة</Link> و<Link href="/refund-policy">سياسة الاسترداد</Link>.</> }}
    />
  );
}
