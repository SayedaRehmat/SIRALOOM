"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode } from "react";
import { Wordmark } from "./brand";
import { useLanguage } from "../lib/i18n";
import { LanguageSwitcher } from "./language-switcher";

export function SiteShell({ children, showLanguageSwitcher = true }: { children: ReactNode; showLanguageSwitcher?: boolean }) {
  const { language } = useLanguage();
  const L = (en: string, ar: string) => (language === "ar" ? ar : en);
  const path = usePathname();
  const nav: Array<[string, string, string]> = [
    ["/services", "Platform", "المنصة"],
    ["/services/variant", "Germline", "Germline"],
    ["/about", "Laboratories", "للمختبرات"],
    ["/contact", "Contact", "تواصل"],
  ];
  return (
    <div className="site">
      <header className="sl-header" role="banner">
        <div className="sl-wrap">
          <Link href="/" aria-label="SIRALOOM"><Wordmark size={17} /></Link>
          <nav className="sl-nav" aria-label={L("Main", "الرئيسية")}>
            {nav.map(([href, en, ar]) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>{L(en, ar)}</Link>)}
          </nav>
          <div className="sl-actions">
            {showLanguageSwitcher && <LanguageSwitcher />}
            <Link className="btn btn-quiet" href="/login">{L("Sign in", "تسجيل الدخول")}</Link>
            <Link className="btn btn-primary" href="/contact">{L("Request a demo", "اطلب عرضاً")}</Link>
          </div>
        </div>
      </header>
      {children}
      <footer className="sl-footer">
        <div className="sl-wrap">
          <div>
            <Wordmark size={15} />
            <p>{L("The genomic laboratory platform. Separate tools, data and decisions, woven into one record.", "منصة المختبر الجينومي. أدوات وبيانات وقرارات منفصلة، منسوجة في سجل واحد.")}</p>
          </div>
          <div><h4>{L("Platform", "المنصة")}</h4><Link href="/services">{L("Overview", "نظرة عامة")}</Link><Link href="/services/variant">SIRALOOM Germline</Link></div>
          <div><h4>{L("Laboratories", "المختبرات")}</h4><Link href="/about">{L("Deployment and governance", "النشر والحوكمة")}</Link><Link href="/pricing">{L("Plans", "الخطط")}</Link><Link href="/contact">{L("Contact", "تواصل")}</Link></div>
          <div><h4>{L("Legal", "قانوني")}</h4><Link href="/privacy">{L("Privacy", "الخصوصية")}</Link><Link href="/terms">{L("Terms", "الشروط")}</Link><Link href="/license-agreement">{L("License agreement", "اتفاقية الترخيص")}</Link><Link href="/refund-policy">{L("Refunds", "الاسترداد")}</Link></div>
        </div>
        <div className="sl-legal"><span>© {new Date().getFullYear()} SIRALOOM</span><span>{L("For laboratory use under the laboratory's own validation and sign-out.", "للاستخدام المختبري وفق تحقق المختبر واعتماده.")}</span></div>
      </footer>
    </div>
  );
}
