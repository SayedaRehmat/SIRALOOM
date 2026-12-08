"use client";
import Link from "next/link";
import { LegalPage } from "../../../components/legal-page";

const MAIL = <a href="mailto:siralooms@gmail.com">siralooms@gmail.com</a>;
const TEL = <a href="tel:+923211906738" dir="ltr">+92 321 1906738</a>;

export default function Terms() {
  return (
    <LegalPage
      title={{ en: "Terms of Service", ar: "شروط الخدمة" }}
      effective={{ en: "Effective 11 November 2026", ar: "سارية اعتباراً من 11 نوفمبر 2026" }}
      sections={[
        { heading: { en: "Using SIRALOOM", ar: "استخدام SIRALOOM" }, body: [
          { en: "SIRALOOM provides software for genomic laboratory workflows, variant interpretation, evidence review, case management and reporting, as included in your plan or deployment agreement. By accessing the service, you agree to these terms and applicable law.",
            ar: "توفر SIRALOOM برمجيات لسير العمل في المختبرات الجينومية وتفسير المتغيرات ومراجعة الأدلة وإدارة الحالات وإعداد التقارير، وفق ما تتضمنه خطتك أو اتفاقية النشر. وباستخدامك الخدمة فإنك توافق على هذه الشروط وعلى القانون المعمول به." },
        ] },
        { heading: { en: "Accounts and laboratory responsibilities", ar: "الحسابات ومسؤوليات المختبر" }, body: [
          { en: "You must provide accurate account information, protect your credentials and use the service only with proper authorisation. Organisations are responsible for their users, access permissions, lawful collection and submission of data, and the security of their own devices and infrastructure.",
            ar: "يجب تقديم معلومات حساب صحيحة وحماية بيانات الدخول واستخدام الخدمة بتفويض سليم فقط. وتتحمل المؤسسات مسؤولية مستخدميها وصلاحيات الوصول وجمع البيانات وإرسالها بصورة مشروعة، وأمن أجهزتها وبنيتها التحتية." },
          { en: "The laboratory and its qualified professionals remain responsible for checking results, applying appropriate validation and quality procedures, making clinical decisions, and approving or issuing reports. SIRALOOM is decision-support software; it does not replace professional judgement or applicable clinical, laboratory or regulatory requirements.",
            ar: "يظل المختبر ومختصوه المؤهلون مسؤولين عن التحقق من النتائج وتطبيق إجراءات التحقق والجودة المناسبة واتخاذ القرارات السريرية واعتماد التقارير أو إصدارها. SIRALOOM برنامج لدعم القرار، ولا يحل محل الحكم المهني أو المتطلبات السريرية والمخبرية والتنظيمية المعمول بها." },
        ] },
        { heading: { en: "Subscriptions and payments", ar: "الاشتراكات والمدفوعات" }, body: [
          { en: <>Plan features, fees and billing periods are shown at checkout or in your written agreement. Paddle is the Merchant of Record for purchases made through SIRALOOM checkout and handles payment processing. Refunds and cancellation are explained in our <Link href="/refund-policy">Refund Policy</Link>.</>,
            ar: <>تظهر مزايا الخطة ورسومها وفترات الفوترة عند الدفع أو في اتفاقيتك المكتوبة. وتعمل Paddle بصفتها التاجر المسجل للمشتريات التي تتم عبر صفحة الدفع في SIRALOOM وتتولى معالجة المدفوعات. وتوضح <Link href="/refund-policy">سياسة الاسترداد</Link> أحكام الاسترداد والإلغاء.</> },
        ] },
        { heading: { en: "Acceptable use and service changes", ar: "الاستخدام المقبول وتغييرات الخدمة" }, body: [
          { en: "You must not misuse the service, attempt unauthorised access, interfere with its operation, or use it unlawfully. Features, integrations and availability may change as the product develops. Any deployment-specific commitments are governed by the applicable written agreement.",
            ar: "يُحظر إساءة استخدام الخدمة أو محاولة الوصول غير المصرح به أو التدخل في تشغيلها أو استخدامها بصورة غير مشروعة. وقد تتغير المزايا والتكاملات والإتاحة مع تطور المنتج. وتخضع أي التزامات خاصة بالنشر للاتفاقية المكتوبة المعمول بها." },
        ] },
        { heading: { en: "Contact", ar: "التواصل" }, body: [
          { en: <>For questions about these terms or SIRALOOM support, email {MAIL} or call {TEL}.</>,
            ar: <>للاستفسار عن هذه الشروط أو عن دعم SIRALOOM، راسلنا على {MAIL} أو اتصل على {TEL}.</> },
        ] },
      ]}
      footer={{ en: <>See our <Link href="/privacy">Privacy Policy</Link> for data handling and our <Link href="/refund-policy">Refund Policy</Link> for refund requests.</>,
        ar: <>راجع <Link href="/privacy">سياسة الخصوصية</Link> لمعالجة البيانات و<Link href="/refund-policy">سياسة الاسترداد</Link> لطلبات الاسترداد.</> }}
    />
  );
}
