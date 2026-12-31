"use client";
import Link from "next/link";
import { LegalPage } from "../../../components/legal-page";
import { EMAIL } from "../../../lib/contact";

const MAIL = <a href={`mailto:${EMAIL}`}>{EMAIL}</a>;

export default function RefundPolicy() {
  return (
    <LegalPage
      title={{ en: "Refund Policy", ar: "سياسة الاسترداد" }}
      effective={{ en: "Effective 28 December 2026", ar: "سارية اعتباراً من 28 ديسمبر 2026" }}
      sections={[
        { heading: { en: "Try first, then pay", ar: "جرّب أولًا ثم ادفع" }, body: [
          { en: <>Use the free trial of 7 days and 10 analyses to see if SIRALOOM fits your laboratory. After we have sent the license file for a paid license, the payment is normally not returned, also when the software is not used or fewer analyses are needed.</>,
            ar: <>استخدموا التجربة المجانية، وهي 7 أيام و10 تحاليل، لمعرفة ما إذا كان SIRALOOM يناسب مختبركم. وبعد أن نرسل ملف الرخصة المدفوعة لا يُعاد المبلغ عادةً، حتى إذا لم يُستخدم البرنامج أو احتجتم إلى تحاليل أقل.</> },
        ] },
        { heading: { en: "When we return the money", ar: "متى نعيد المبلغ" }, body: [
          { en: <><>We return:</><ul><li>a payment that was made twice or was too high</li><li>the full payment, if you cancel before we have sent the license file</li><li>the full payment, if we do not send the license file within 14 days after the payment</li><li>the part for the unused time, if a serious fault of SIRALOOM stops your work and we cannot correct it within 30 days after you reported it with the details we need</li></ul></>,
            ar: <><>نعيد ما يلي:</><ul><li>أي مبلغ دُفع مرتين أو كان أعلى من المطلوب</li><li>المبلغ كاملًا إذا ألغيتم قبل أن نرسل ملف الرخصة</li><li>المبلغ كاملًا إذا لم نرسل ملف الرخصة خلال 14 يومًا بعد الدفع</li><li>الجزء المقابل للمدة غير المستخدمة إذا أوقف خطأ جسيم في SIRALOOM عملكم ولم نتمكن من تصحيحه خلال 30 يومًا بعد إبلاغنا به مع التفاصيل التي نحتاجها</li></ul></> },
        ] },
        { heading: { en: "How to ask", ar: "كيف تطلبون ذلك" }, body: [
          { en: <>Write to {MAIL} with the invoice number and the reason. We answer within 14 days. The money goes back the way it came.</>,
            ar: <>راسلونا على {MAIL} مع رقم الفاتورة والسبب. ونرد خلال 14 يومًا. ويعود المبلغ بالطريقة التي دُفع بها.</> },
        ] },
        { heading: { en: "End of a license", ar: "انتهاء الرخصة" }, body: [
          { en: <>A license ends on its end date. It does not renew by itself, so there is nothing to cancel. Your cases and reports stay open.</>,
            ar: <>تنتهي الرخصة في تاريخ انتهائها. ولا تتجدد تلقائيًا، ولذلك لا حاجة إلى إلغائها. وتبقى حالاتكم وتقاريركم متاحة.</> },
        ] },
      ]}
      footer={{ en: <>Rights that the law gives you and that cannot be excluded stay as they are. See also our <Link href="/license-agreement">License Agreement</Link>.</>,
        ar: <>تبقى الحقوق التي يمنحها لكم القانون ولا يمكن استبعادها كما هي. راجع أيضًا <Link href="/license-agreement">اتفاقية الترخيص</Link>.</> }}
    />
  );
}
