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
    ["/evidence", "Results", "النتائج"],
    ["/about", "Laboratories", "للمختبرات"],
    ["/security", "Security", "الأمن"],
    ["/pricing", "Pricing", "الأسعار"],
  ];
  return (
    <div className="site">
      <header className="sl-header" role="banner">
        <div className="sl-wrap">
          <Link href="/" aria-label="SIRALOOM"><Wordmark size={25} color="var(--sl-lilac-800)" /></Link>
          <nav className="sl-nav" aria-label={L("Main", "الرئيسية")}>
            {nav.map(([href, en, ar]) => <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>{L(en, ar)}</Link>)}
          </nav>
          <div className="sl-actions">
            {showLanguageSwitcher && <LanguageSwitcher />}
            <Link className="btn btn-quiet sl-signin" href="/login">{L("Sign in", "تسجيل الدخول")}</Link>
            <Link className="btn btn-primary" href="/contact">{L("Request a pilot", "اطلب تجربة")}</Link>
            <details className="sl-menu"><summary>{L("Menu", "القائمة")}</summary><nav aria-label={L("Menu", "القائمة")}>
              {[...nav, ["/contact", "Contact", "تواصل"], ["/login", "Sign in", "تسجيل الدخول"]].map(([href, en, ar]) => <Link key={href} href={href}>{L(en, ar)}</Link>)}
            </nav></details>
          </div>
        </div>
      </header>
      {children}
      <footer className="sl-footer">
        <div className="sl-wrap">
          <div>
            <Wordmark size={25} color="#F5F0EA" />
            <p>{L("The platform for genomic laboratories.", "منصة المختبرات الجينومية.")}</p>
          </div>
          <div><h4>{L("Platform", "المنصة")}</h4><Link href="/services">{L("Overview", "نظرة عامة")}</Link><Link href="/services/variant">SIRALOOM Germline</Link><Link href="/evidence">{L("Results", "النتائج")}</Link><Link href="/demo">{L("Video", "الفيديو")}</Link></div>
          <div><h4>{L("Laboratories", "المختبرات")}</h4><Link href="/about">{L("Deployment and validation", "النشر والتحقق")}</Link><Link href="/security">{L("Security and privacy", "الأمن والخصوصية")}</Link><Link href="/pricing">{L("Plans", "الخطط")}</Link><Link href="/contact">{L("Contact", "تواصل")}</Link></div>
          <div><h4>{L("Legal", "قانوني")}</h4><Link href="/privacy">{L("Privacy", "الخصوصية")}</Link><Link href="/terms">{L("Terms", "الشروط")}</Link><Link href="/license-agreement">{L("License agreement", "اتفاقية الترخيص")}</Link><Link href="/refund-policy">{L("Refunds", "الاسترداد")}</Link></div>
        </div>
        <div className="sl-legal"><span>© {new Date().getFullYear()} SIRALOOM</span><span>{L("For qualified laboratory professionals, under the laboratory's own validation. Not an approved medical device.", "للمختصين المؤهلين في المختبرات، وفق تحقق المختبر نفسه. ليس جهازًا طبيًا معتمدًا.")}</span></div>
      </footer>
    </div>
  );
}
