"use client";
import Link from "next/link";
import { LegalPage } from "../../../components/legal-page";
import { EMAIL } from "../../../lib/contact";

const MAIL = <a href={`mailto:${EMAIL}`}>{EMAIL}</a>;

export default function Terms() {
  return (
    <LegalPage
      title={{ en: "Terms of Service", ar: "شروط الخدمة" }}
      effective={{ en: "Effective 28 December 2026", ar: "سارية اعتباراً من 28 ديسمبر 2026" }}
      sections={[
        { heading: { en: "What we sell", ar: "ماذا نبيع" }, body: [
          { en: <>SIRALOOM sells a license to use software. A laboratory installs the software on its own server and uses it to work on VCF files: variant interpretation, review, reports and reanalysis. The license includes the program, a license file, updates during the license and support by email.</>,
            ar: <>تبيع SIRALOOM رخصة لاستخدام برنامج. يثبّت المختبر البرنامج على خادمه الخاص ويستخدمه للعمل على ملفات VCF: تفسير المتغيرات والمراجعة والتقارير وإعادة التحليل. وتشمل الرخصة البرنامج وملف الرخصة والتحديثات خلال مدة الرخصة والدعم عبر البريد الإلكتروني.</> },
        ] },
        { heading: { en: "What we do not do", ar: "ما الذي لا نقوم به" }, body: [
          { en: <>We do not host your data, sequence samples, run your laboratory, interpret results for you, sign reports or give medical advice. We have no access to your server, accounts, files, patients or reports.</>,
            ar: <>نحن لا نستضيف بياناتكم، ولا نجري تسلسل العينات، ولا ندير مختبركم، ولا نفسر النتائج نيابة عنكم، ولا نوقّع التقارير، ولا نقدم استشارات طبية. وليس لدينا أي وصول إلى خادمكم أو حساباتكم أو ملفاتكم أو مرضاكم أو تقاريركم.</> },
        ] },
        { heading: { en: "What the laboratory is responsible for", ar: "مسؤوليات المختبر" }, body: [
          { en: <>The laboratory is responsible for its server, backups, accounts and data, for the consent of patients and for the laws that apply to it. It validates the software with its own samples before use for patients. A qualified person checks every result and approves every report.</>,
            ar: <>المختبر مسؤول عن خادمه ونسخه الاحتياطية وحساباته وبياناته، وعن موافقة المرضى، وعن القوانين التي تسري عليه. ويتحقق من صلاحية البرنامج بعيناته الخاصة قبل استخدامه للمرضى. ويراجع شخص مؤهل كل نتيجة ويعتمد كل تقرير.</> },
        ] },
        { heading: { en: "Free trial, price and payment", ar: "التجربة المجانية والسعر والدفع" }, body: [
          { en: <>The free trial lasts 7 days and includes 10 analyses. After it, a paid license is needed to start new analyses. The price is in your written offer or invoice. We send the license file after the payment. Nothing renews or is charged automatically.</>,
            ar: <>تستمر التجربة المجانية 7 أيام وتشمل 10 تحاليل. وبعدها يلزم ترخيص مدفوع لبدء تحاليل جديدة. والسعر مذكور في العرض المكتوب أو الفاتورة. ونرسل ملف الرخصة بعد الدفع. ولا يتجدد شيء ولا يُخصم أي مبلغ تلقائيًا.</> },
        ] },
        { heading: { en: "The full agreement", ar: "الاتفاقية الكاملة" }, body: [
          { en: <>The <Link href="/license-agreement">License Agreement</Link> has all the rules for using the software, with the limits of liability. It is accepted before the installation. If this page and the agreement differ, the agreement applies.</>,
            ar: <>تتضمن <Link href="/license-agreement">اتفاقية الترخيص</Link> كل قواعد استخدام البرنامج وحدود المسؤولية. ويجري قبولها قبل التثبيت. وإذا اختلفت هذه الصفحة عن الاتفاقية فإن الاتفاقية هي التي تسري.</> },
        ] },
        { heading: { en: "Contact", ar: "التواصل" }, body: [
          { en: <>Questions about these terms: {MAIL}.</>,
            ar: <>للاستفسار عن هذه الشروط: {MAIL}.</> },
        ] },
      ]}
      footer={{ en: <>See also our <Link href="/privacy">Privacy Policy</Link> and <Link href="/refund-policy">Refund Policy</Link>.</>,
        ar: <>راجع أيضًا <Link href="/privacy">سياسة الخصوصية</Link> و<Link href="/refund-policy">سياسة الاسترداد</Link>.</> }}
    />
  );
}
