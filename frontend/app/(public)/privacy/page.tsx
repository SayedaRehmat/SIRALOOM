"use client";
import Link from "next/link";
import { LegalPage } from "../../../components/legal-page";
import { EMAIL } from "../../../lib/contact";

const MAIL = <a href={`mailto:${EMAIL}`}>{EMAIL}</a>;

export default function Privacy() {
  return (
    <LegalPage
      title={{ en: "Privacy Policy", ar: "سياسة الخصوصية" }}
      effective={{ en: "Effective 28 December 2026", ar: "سارية اعتباراً من 28 ديسمبر 2026" }}
      sections={[
        { heading: { en: "Data in the software: we do not have it", ar: "البيانات داخل البرنامج: ليست لدينا" }, body: [
          { en: <>SIRALOOM runs on the laboratory&apos;s own server. Accounts, patients, VCF files, cases, reports and logs stay there. We have no access to them, and the software does not send them to us.</>,
            ar: <>يعمل SIRALOOM على خادم المختبر نفسه. وتبقى هناك الحسابات وبيانات المرضى وملفات VCF والحالات والتقارير والسجلات. وليس لدينا أي وصول إليها، ولا يرسلها البرنامج إلينا.</> },
          { en: <>The laboratory decides about these data and is responsible for them. If you are a patient or a member of the staff and want to see, correct or delete your data, ask your laboratory. We cannot do it, because we do not have them.</>,
            ar: <>المختبر هو من يقرر بشأن هذه البيانات وهو المسؤول عنها. إذا كنت مريضًا أو موظفًا وأردت الاطلاع على بياناتك أو تصحيحها أو حذفها فتواصل مع مختبرك. لا يمكننا فعل ذلك لأنها ليست لدينا.</> },
        ] },
        { heading: { en: "Online check of a license", ar: "التحقق من الرخصة عبر الإنترنت" }, body: [
          { en: <>Some licenses need an online check. The software then reads a public list of canceled license numbers from this website a few times a day. It sends no name, license number, use figures or patient data. As with every visit to a website, the hosting company (Vercel) sees the internet address of the server.</>,
            ar: <>تحتاج بعض الرخص إلى تحقق عبر الإنترنت. عندئذ يقرأ البرنامج عدة مرات في اليوم قائمة عامة بأرقام الرخص الملغاة من هذا الموقع. ولا يرسل أي اسم أو رقم رخصة أو أرقام استخدام أو بيانات مرضى. وكما في كل زيارة لموقع، ترى الشركة المستضيفة (Vercel) عنوان الإنترنت للخادم.</> },
        ] },
        { heading: { en: "What we do receive", ar: "ما الذي نستلمه" }, body: [
          { en: <><>We receive only what you send us:</><ul><li>your name, email, laboratory and the plan you ask for</li><li>your acceptance of the license agreement</li><li>the installation ID and the machine code of your server, which are numbers without patient data</li><li>your questions, and the details that an invoice needs</li></ul></>,
            ar: <><>نستلم فقط ما ترسلونه إلينا:</><ul><li>اسمك وبريدك الإلكتروني ومختبرك والخطة التي تطلبها</li><li>قبولك لاتفاقية الترخيص</li><li>معرّف التثبيت ورمز الجهاز لخادمكم، وهما رقمان لا يتضمنان بيانات مرضى</li><li>أسئلتكم والتفاصيل اللازمة للفاتورة</li></ul></> },
          { en: <>We use this to send the download link and the license, to answer you and to write invoices. We do not sell it or use it for advertising.</>,
            ar: <>نستخدم ذلك لإرسال رابط التنزيل والرخصة وللرد عليكم ولإعداد الفواتير. ولا نبيعه ولا نستخدمه للإعلانات.</> },
        ] },
        { heading: { en: "Never send us patient data", ar: "لا ترسلوا إلينا بيانات المرضى أبدًا" }, body: [
          { en: <>Please do not send patient data, also not in pictures, files or logs for support. If it happens by mistake, tell us and we delete it.</>,
            ar: <>يرجى عدم إرسال بيانات المرضى، ولا حتى في الصور أو الملفات أو السجلات عند طلب الدعم. وإذا حدث ذلك عن طريق الخطأ فأخبرونا وسنحذفها.</> },
        ] },
        { heading: { en: "This website and our email", ar: "هذا الموقع وبريدنا الإلكتروني" }, body: [
          { en: <>The website has no advertising and no tracking of visitors by us. It stores one cookie for your language. The company that hosts the website (Vercel) and the one that carries our email (Google) process technical data such as the internet address, under their own privacy policies.</>,
            ar: <>لا يحتوي الموقع على إعلانات ولا نتتبع زواره. ويحفظ ملف تعريف ارتباط واحدًا للغتك. وتعالج الشركة التي تستضيف الموقع (Vercel) والشركة التي تنقل بريدنا (Google) بيانات تقنية مثل عنوان الإنترنت، وفق سياسات الخصوصية الخاصة بهما.</> },
        ] },
        { heading: { en: "How long we keep it, and your rights", ar: "مدة الاحتفاظ وحقوقك" }, body: [
          { en: <>We keep emails, licenses and invoices as long as the license, possible claims and tax law need it. You can ask what we have about you, and ask us to correct or delete it: {MAIL}.</>,
            ar: <>نحتفظ بالرسائل والرخص والفواتير ما دامت الرخصة أو المطالبات المحتملة أو قوانين الضرائب تتطلب ذلك. ويمكنك أن تسأل عما لدينا عنك وأن تطلب تصحيحه أو حذفه: {MAIL}.</> },
        ] },
      ]}
      footer={{ en: <>See also our <Link href="/license-agreement">License Agreement</Link> and <Link href="/terms">Terms of Service</Link>.</>,
        ar: <>راجع أيضًا <Link href="/license-agreement">اتفاقية الترخيص</Link> و<Link href="/terms">شروط الخدمة</Link>.</> }}
    />
  );
}
