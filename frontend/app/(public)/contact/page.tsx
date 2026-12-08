"use client";

import { SiteShell } from "../../../components/site-shell";
import { useLanguage } from "../../../lib/i18n";

export default function Contact() {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">{L("Contact", "تواصل")}</p>
          <h1>{L("Talk to the SIRALOOM team.", "تحدث مع فريق SIRALOOM.")}</h1>
          <p className="lede">{L("Demonstrations, installation planning, evaluation with your own data, and support.", "العروض وتخطيط التثبيت والتقييم ببياناتك والدعم.")}</p>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="list-rows">
            <div><strong>{L("Email", "البريد الإلكتروني")}</strong><p className="body"><a href="mailto:siralooms@gmail.com">siralooms@gmail.com</a></p></div>
            <div><strong>{L("Phone", "الهاتف")}</strong><p className="body" dir="ltr" style={{ textAlign: "start" }}><a href="tel:+923211906738">+92 321 1906738</a></p></div>
            <div><strong>{L("Demonstration", "العرض")}</strong><p className="body">{L("A walkthrough of SIRALOOM Germline on a reference exome or trio, or on your own de-identified data.", "جولة على SIRALOOM Germline باستخدام إكسوم أو ثلاثي مرجعي، أو ببياناتك بعد إزالة الهوية.")}</p></div>
            <div><strong>{L("Installation", "التثبيت")}</strong><p className="body">{L("Server sizing, resource installation and validation planning with your bioinformatics team.", "تحديد حجم الخادم وتثبيت الموارد وتخطيط التحقق مع فريق المعلوماتية الحيوية لديك.")}</p></div>
          </div>
        </div></section>
      </main>
    </SiteShell>
  );
}
