"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { useLanguage } from "../lib/i18n";
import type { TranslationKey } from "../lib/messages";

export const CASE_ROUTES = ["/app/case/", "/app/pedigree", "/app/quality", "/app/triage", "/app/review", "/app/reports", "/app/audit"];

/** The open case and its tabs, in the order a laboratory works a case. */
export function CaseBar() {
  const { t } = useLanguage();
  const pathname = usePathname();
  const [caseId, setCaseId] = useState("");
  const [identifier, setIdentifier] = useState("");
  useEffect(() => {
    const read = () => {
      setCaseId(window.localStorage.getItem("siraloom.case_id") ?? "");
      setIdentifier(window.localStorage.getItem("siraloom.case_identifier") ?? "");
    };
    read();
    window.addEventListener("siraloom-case", read);
    return () => window.removeEventListener("siraloom-case", read);
  }, [pathname]);
  const onCaseRoute = CASE_ROUTES.some((r) => pathname.startsWith(r)) || (caseId && pathname === `/app/cases/${caseId}`);
  if (!onCaseRoute || !caseId) return null;
  const tabs: Array<[string, TranslationKey]> = [
    [`/app/cases/${caseId}`, "caseTabs.overview"],
    ["/app/case/clinical", "caseTabs.clinical"],
    ["/app/pedigree", "caseTabs.family"],
    ["/app/case/analysis", "caseTabs.analysis"],
    ["/app/quality", "caseTabs.quality"],
    ["/app/triage", "caseTabs.triage"],
    ["/app/case/variants", "caseTabs.variants"],
    ["/app/review", "caseTabs.review"],
    ["/app/reports", "caseTabs.reportability"],
    ["/app/case/report", "caseTabs.report"],
    ["/app/audit", "caseTabs.audit"],
  ];
  return (
    <div className="case-bar">
      <div className="case-bar-head">
        <Link href="/app/cases" className="case-bar-back">{t("caseTabs.allCases")}</Link>
        <span className="case-bar-sep">/</span>
        <strong dir="ltr">{identifier || caseId.slice(0, 8)}</strong>
      </div>
      <nav className="case-tabs" aria-label={t("caseTabs.label")}>
        {tabs.map(([href, key]) => {
          const active = pathname === href || (href !== `/app/cases/${caseId}` && pathname.startsWith(href));
          return <Link key={href} href={href} className={active ? "active" : undefined} aria-current={active ? "page" : undefined}>{t(key)}</Link>;
        })}
      </nav>
    </div>
  );
}
