"use client";
import Link from "next/link";
import { LegalPage } from "../../../components/legal-page";

const MAIL = <a href="mailto:siralooms@gmail.com">siralooms@gmail.com</a>;
const TEL = <a href="tel:+923211906738" dir="ltr">+92 321 1906738</a>;
const BUYER = (text: string) => <a href="https://paddle.net" target="_blank" rel="noreferrer">{text}</a>;
const POLICY = (text: string) => <a href="https://www.paddle.com/legal/refund-policy" target="_blank" rel="noreferrer">{text}</a>;

export default function RefundPolicy() {
  return (
    <LegalPage
      title={{ en: "Refund Policy", ar: "سياسة الاسترداد" }}
      effective={{ en: "Effective 11 November 2026", ar: "سارية اعتباراً من 11 نوفمبر 2026" }}
      sections={[
        { heading: { en: "When a refund may be considered", ar: "متى يمكن النظر في الاسترداد" }, body: [
          { en: "You may submit a refund request within 14 calendar days of a transaction for review. This is a request period, not an automatic money-back guarantee. Refunds are assessed case by case and are subject to Paddle's refund policy and applicable law. Paddle may approve a full or partial refund or decline a discretionary request.",
            ar: "يمكنك تقديم طلب استرداد للمراجعة خلال 14 يوماً تقويمياً من تاريخ المعاملة. وهذه مدة لتقديم الطلب وليست ضماناً تلقائياً لاسترداد المبلغ. ويُقيَّم كل طلب على حدة، ويخضع لسياسة الاسترداد لدى Paddle وللقانون المعمول به. وقد توافق Paddle على استرداد كامل أو جزئي، أو ترفض الطلب التقديري." },
          { en: <>Relevant circumstances may include:<ul><li>A duplicate payment or an incorrect charge.</li><li>A material technical defect or service-access failure that prevents you from using the subscription as described and that cannot be resolved after you report it to SIRALOOM and allow a reasonable opportunity for support.</li><li>An accidental or mistaken transaction, or another exceptional circumstance supported by relevant details.</li></ul></>,
            ar: <>من الظروف التي قد تؤخذ في الاعتبار:<ul><li>دفعة مكررة أو رسوم غير صحيحة.</li><li>عيب تقني جوهري أو تعذر في الوصول إلى الخدمة يمنع استخدام الاشتراك كما هو موصوف، ولم يمكن حله بعد إبلاغ SIRALOOM وإتاحة فرصة معقولة للدعم.</li><li>معاملة تمت عن طريق الخطأ، أو ظرف استثنائي آخر مدعوم بالتفاصيل اللازمة.</li></ul></> },
          { en: "In reviewing a request, Paddle may consider the reason for the request, the nature of the subscription, the extent of service use or consumption, transaction details and any applicable contractual or legal requirements.",
            ar: "عند مراجعة الطلب، قد تراعي Paddle سبب الطلب وطبيعة الاشتراك ومدى استخدام الخدمة أو استهلاكها وتفاصيل المعاملة وأي متطلبات تعاقدية أو قانونية معمول بها." },
        ] },
        { heading: { en: "When a discretionary refund is not normally available", ar: "متى لا يُمنح الاسترداد التقديري عادةً" }, body: [
          { en: "To the extent permitted by law, a refund is not normally granted solely because you change your mind, do not use the subscription, no longer need the service, or did not cancel before a renewal charge. Extensive use of the service may also be taken into account when a discretionary refund is reviewed. These conditions do not restrict refunds or remedies required by applicable law, including rights relating to a service that is faulty or not provided as described.",
            ar: "في الحدود التي يسمح بها القانون، لا يُمنح الاسترداد عادةً لمجرد تغيير رأيك أو عدم استخدام الاشتراك أو انتفاء حاجتك إلى الخدمة أو عدم الإلغاء قبل رسوم التجديد. وقد يؤخذ الاستخدام المكثف للخدمة في الاعتبار عند مراجعة طلب الاسترداد التقديري. ولا تقيّد هذه الشروط أي استرداد أو تعويض يفرضه القانون المعمول به، بما في ذلك الحقوق المتعلقة بخدمة معيبة أو غير مقدمة كما هو موصوف." },
        ] },
        { heading: { en: "How to request a refund", ar: "كيفية طلب الاسترداد" }, body: [
          { en: <>SIRALOOM payments are processed by Paddle, our Merchant of Record. Submit your request through {BUYER("Paddle Buyer Support")} or the support link in your Paddle receipt. Include your order reference, checkout email and a brief explanation of the issue. For a technical or access problem, contact SIRALOOM first at {MAIL} so we can investigate and try to resolve it. Paddle handles payment and refund decisions under its {POLICY("refund policy")}.</>,
            ar: <>تعالج Paddle، بصفتها التاجر المسجل، مدفوعات SIRALOOM. قدّم طلبك عبر {BUYER("دعم المشترين في Paddle")} أو رابط الدعم في إيصال Paddle، مع رقم الطلب والبريد الإلكتروني المستخدم في الدفع وشرح موجز للمشكلة. وفي حال وجود مشكلة تقنية أو مشكلة في الوصول، تواصل مع SIRALOOM أولاً عبر {MAIL} لنتحقق منها ونعمل على حلها. وتتخذ Paddle قرارات الدفع والاسترداد وفق {POLICY("سياسة الاسترداد")} الخاصة بها.</> },
        ] },
        { heading: { en: "Subscription cancellation", ar: "إلغاء الاشتراك" }, body: [
          { en: "You can cancel a subscription using the subscription-management link in your Paddle receipt. Cancellation prevents future renewals and normally takes effect at the end of the current billing period. It does not automatically refund a previous payment. If you want a payment reviewed, submit a separate refund request to Paddle.",
            ar: "يمكنك إلغاء الاشتراك عبر رابط إدارة الاشتراك في إيصال Paddle. ويمنع الإلغاء التجديدات المستقبلية ويسري عادةً في نهاية فترة الفوترة الحالية، ولا يترتب عليه استرداد تلقائي لأي دفعة سابقة. وإذا رغبت في مراجعة دفعة ما، فقدّم طلب استرداد منفصلاً إلى Paddle." },
        ] },
        { heading: { en: "Technical support and contact", ar: "الدعم التقني والتواصل" }, body: [
          { en: <>If a technical issue prevents you from accessing the service, contact SIRALOOM at {MAIL} or {TEL}.</>,
            ar: <>إذا حالت مشكلة تقنية دون وصولك إلى الخدمة، تواصل مع SIRALOOM عبر {MAIL} أو {TEL}.</> },
        ] },
      ]}
      footer={{ en: <>This policy does not limit any mandatory consumer rights that apply in your country. Paddle&apos;s policy and applicable law may provide additional rights or remedies. See our <Link href="/terms">Terms of Service</Link> and <Link href="/privacy">Privacy Policy</Link>.</>,
        ar: <>لا تقيّد هذه السياسة أي حقوق إلزامية للمستهلك معمول بها في بلدك، وقد توفر سياسة Paddle والقانون المعمول به حقوقاً أو تعويضات إضافية. راجع <Link href="/terms">شروط الخدمة</Link> و<Link href="/privacy">سياسة الخصوصية</Link>.</> }}
    />
  );
}
