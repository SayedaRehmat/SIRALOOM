"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { uiLocale } from "../lib/locale";
import { useLanguage } from "../lib/i18n";
import { apiJson } from "../lib/api-client";
import type { TranslationKey } from "../lib/messages";

export const CASE_ROUTES = ["/app/case/", "/app/pedigree", "/app/quality", "/app/triage", "/app/review", "/app/reports", "/app/audit"];

/** The open case and its tabs, in the order a laboratory works a case. */
export function CaseBar() {
  const { t, label } = useLanguage();
  const pathname = usePathname();
  const router = useRouter();
  const [caseId, setCaseId] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [analyses, setAnalyses] = useState<Array<{ analysis_id: string; analysis_version?: number; status?: string; created_at?: string }>>([]);
  const [analysisId, setAnalysisId] = useState("");
  useEffect(() => {
    const read = () => {
      setCaseId(window.localStorage.getItem("siraloom.case_id") ?? "");
      setIdentifier(window.localStorage.getItem("siraloom.case_identifier") ?? "");
    };
    read();
    // A case tab opened without a selected case goes to the case list.
    if (!window.localStorage.getItem("siraloom.case_id") && ["/app/case/", "/app/pedigree", "/app/quality", "/app/triage"].some((r) => pathname.startsWith(r))) router.replace("/app/cases");
    setAnalysisId(window.localStorage.getItem("siraloom.analysis_id") ?? "");
    window.addEventListener("siraloom-case", read);
    return () => window.removeEventListener("siraloom-case", read);
  }, [pathname]);
  useEffect(() => {
    if (!caseId) return;
    let cancelled = false;
    apiJson(`/cases/${caseId}`).then((data: any) => {
      if (cancelled) return;
      const rows = (Array.isArray(data?.analyses) ? data.analyses : []).slice().sort((a: any, b: any) => String(b.created_at ?? "").localeCompare(String(a.created_at ?? "")));
      setAnalyses(rows);
      const stored = window.localStorage.getItem("siraloom.analysis_id") ?? "";
      if (rows.length && !rows.some((r: any) => r.analysis_id === stored)) {
        window.localStorage.setItem("siraloom.analysis_id", rows[0].analysis_id);
        setAnalysisId(rows[0].analysis_id);
      }
    }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [caseId]);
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
        {analyses.length > 0 && <select className="case-bar-analysis" aria-label={t("caseTabs.analysisVersion")} value={analysisId} onChange={(e) => { window.localStorage.setItem("siraloom.analysis_id", e.target.value); window.location.reload(); }}>
          {analyses.map((a, i) => <option key={a.analysis_id} value={a.analysis_id}>{t("caseTabs.analysisVersion")} {analyses.length - i} · {label(a.status)}{a.created_at ? ` · ${new Date(a.created_at).toLocaleDateString(uiLocale(), { day: "numeric", month: "short" })} ${new Date(a.created_at).toLocaleTimeString(uiLocale(), { hour: "2-digit", minute: "2-digit" })}` : ""}</option>)}
        </select>}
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
