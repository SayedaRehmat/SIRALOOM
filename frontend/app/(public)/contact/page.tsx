"use client";

import { SiteShell } from "../../../components/site-shell";
import { EMAIL } from "../../../lib/contact";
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
          <p className="lede">{L("Plan a pilot, see a demonstration or ask for a quotation.", "خطّط لتجربة أو شاهد عرضًا أو اطلب عرض سعر.")}</p>
          <div className="hero-actions"><a className="btn btn-primary btn-lg" href={`mailto:${EMAIL}?subject=${encodeURIComponent(L("SIRALOOM pilot", "تجربة SIRALOOM"))}`}>{L("Write to us", "اكتب إلينا")}</a></div>
        </div></section>
        <section className="section"><div className="sl-wrap">
          <div className="list-rows">
            <div><strong>{L("Email", "البريد الإلكتروني")}</strong><p className="body"><a href={`mailto:${EMAIL}`}>{EMAIL}</a></p></div>
            <div><strong>{L("Phone", "الهاتف")}</strong><p className="body" dir="ltr" style={{ textAlign: "start" }}><a href="tel:+923211906738">+92 321 1906738</a></p></div>
            <div><strong>{L("Pilot", "التجربة")}</strong><p className="body">{L("Evaluate SIRALOOM free of charge on your own server, with de-identified cases and your current results for comparison. Tell us your laboratory, your assays and your monthly volume.", "قيّموا SIRALOOM مجانًا على خادمكم، بحالات مجهولة الهوية وبنتائجكم الحالية للمقارنة. أخبرونا باسم مختبركم وفحوصكم وحجم العمل الشهري.")}</p></div>
            <div><strong>{L("Demonstration", "العرض")}</strong><p className="body">{L("A guided walkthrough on a reference exome or trio, arranged around your questions.", "جولة موجّهة على إكسوم أو ثلاثي مرجعي، مرتبة حول أسئلتكم.")}</p></div>
            <div><strong>{L("Implementation", "التنفيذ")}</strong><p className="body">{L("Server sizing, reference data, LIMS integration and validation planning with your team.", "تحديد حجم الخادم والبيانات المرجعية والتكامل مع نظام المختبر وتخطيط التحقق مع فريقكم.")}</p></div>
          </div>
        </div></section>
      </main>
    </SiteShell>
  );
}
