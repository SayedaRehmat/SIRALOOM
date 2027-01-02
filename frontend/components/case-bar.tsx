"use client";

import { ERASE_ROLES } from "../lib/my-role";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { showActiveTab } from "../lib/show-active-tab";
import { useLive } from "../lib/live";
import { setAnalysisFinished } from "../lib/analysis-state";
import { uiLocale } from "../lib/locale";
import { useLanguage } from "../lib/i18n";
import { apiJson } from "../lib/api-client";
import { canGenerateOrEvaluateReports } from "../lib/report-permissions.mjs";
import type { TranslationKey } from "../lib/messages";

export const CASE_ROUTES = ["/app/case/", "/app/pedigree", "/app/quality", "/app/triage", "/app/review", "/app/reports", "/app/audit"];

/** The open case and its tabs, in the order a laboratory works a case. */
export function CaseBar() {
  const { t, label } = useLanguage();
  const pathname = usePathname();
  const router = useRouter();
  const [caseId, setCaseId] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [analyses, setAnalyses] = useState<Array<{ analysis_id: string; analysis_version?: number; status?: string; created_at?: string; archive?: { status?: string } | null; clinical_changes?: string[]; missing_sources?: string[]; results_complete?: boolean; gene_panel?: { names: string[]; gene_count: number } | null }>>([]);
  const [role, setRole] = useState("");
  const [priority, setPriority] = useState("ROUTINE");
  const [cancelled, setCancelled] = useState<{ at?: string; reason?: string | null } | null>(null);
  const [place, setPlace] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const [analysisId, setAnalysisId] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    // A link may name the case (?case=…): it replaces the case opened before, together with its name and analysis.
    const linked = new URLSearchParams(window.location.search).get("case");
    if (linked && linked !== window.localStorage.getItem("siraloom.case_id")) {
      window.localStorage.setItem("siraloom.case_id", linked);
      window.localStorage.removeItem("siraloom.case_identifier");
      window.localStorage.removeItem("siraloom.analysis_id");
      window.dispatchEvent(new Event("siraloom-case"));
    }
    const read = () => {
      setCaseId(window.localStorage.getItem("siraloom.case_id") ?? "");
      setIdentifier(window.localStorage.getItem("siraloom.case_identifier") ?? "");
      setAnalysisId(window.localStorage.getItem("siraloom.analysis_id") ?? "");
      setRefresh((n) => n + 1);
    };
    read();
    // A case tab opened without a selected case goes to the case list.
    if (!window.localStorage.getItem("siraloom.case_id") && ["/app/case/", "/app/pedigree", "/app/quality", "/app/triage"].some((r) => pathname.startsWith(r))) router.replace("/app/cases");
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
      setPriority(data?.priority ?? "ROUTINE");
      setCancelled(data?.order_cancelled ?? null);
      if (data?.case_identifier) { setIdentifier(data.case_identifier); window.localStorage.setItem("siraloom.case_identifier", data.case_identifier); }
      const stored = window.localStorage.getItem("siraloom.analysis_id") ?? "";
      if (rows.length && !rows.some((r: any) => r.analysis_id === stored)) {
        window.localStorage.setItem("siraloom.analysis_id", rows[0].analysis_id);
        setAnalysisId(rows[0].analysis_id);
        // The page below was drawn without an analysis: show the newest one now, not only after the next visit.
        if (pathname !== `/app/cases/${caseId}`) window.location.reload();
      } else if (!rows.length && stored) {
        window.localStorage.removeItem("siraloom.analysis_id");   // of the case opened before: another patient
        setAnalysisId("");
      }
    }).catch(() => undefined);
    return () => { cancelled = true; };
  }, [caseId, refresh]);
  useEffect(() => { apiJson("/auth/session").then((s: any) => setRole(s?.role ?? "")).catch(() => undefined); }, []);
  // Another person works on the same case: the open page may hold typed text, so it says so instead of replacing itself.
  const [change, setChange] = useState<{ event_id: string | null; event_type?: string; occurred_at?: string; actor_name?: string | null } | null>(null);
  const knownChange = useRef<string | null | undefined>(undefined);
  const readChange = async () => {
    if (!caseId || pathname === "/app/audit" || pathname.startsWith("/app/cases/")) return;  // these two renew themselves
    const latest: any = await apiJson(`/cases/${caseId}/last-change`).catch(() => null);
    if (!latest) return;
    if (knownChange.current === undefined) knownChange.current = latest.event_id;
    else if (latest.event_id && latest.event_id !== knownChange.current) setChange(latest);
  };
  useEffect(() => { knownChange.current = undefined; setChange(null); void readChange(); }, [caseId, pathname]);
  useLive(readChange, 15);
  const current = analyses.find((a) => a.analysis_id === analysisId);
  const currentStatus = current?.status;
  useEffect(() => {
    setPlace(null);
    if (!analysisId || currentStatus !== "QUEUED") return;
    let stopped = false;
    const read = () => apiJson(`/analyses/${analysisId}`).then((data: any) => { if (!stopped) setPlace(data?.queue_place ?? null); }).catch(() => undefined);
    read();
    const timer = window.setInterval(read, 30000);
    return () => { stopped = true; window.clearInterval(timer); };
  }, [analysisId, currentStatus, priority]);
  const active = ["CREATED", "QUEUED", "RUNNING"].includes(currentStatus ?? "");
  // Lists opened while the analysis works hold no frequency or ClinVar class yet and look finished.
  const [seenUnfinished, setSeenUnfinished] = useState("");
  useEffect(() => { if (active) setSeenUnfinished(analysisId); }, [active, analysisId]);
  const showsResults = ["/app/quality", "/app/triage", "/app/case/variants", "/app/review", "/app/reports"].some((r) => pathname.startsWith(r));
  const unfinished = !showsResults || !currentStatus ? null : active ? (current?.results_complete ? "caseTabs.writingReport" : "caseTabs.stillRunning") : ["FAILED", "CANCELLED"].includes(currentStatus) ? "caseTabs.notFinished" : null;
  useEffect(() => { setAnalysisFinished(currentStatus ? !active && !["FAILED", "CANCELLED"].includes(currentStatus) : null); return () => setAnalysisFinished(null); }, [active, currentStatus]);
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setRefresh((n) => n + 1), 15000);
    return () => window.clearInterval(timer);
  }, [active]);
  const changePriority = async () => {
    setNotice("");
    try {
      const result: any = await apiJson(`/cases/${caseId}/priority`, { method: "POST", body: JSON.stringify({ priority: priority === "URGENT" ? "ROUTINE" : "URGENT" }) });
      setPriority(result.priority);
    } catch (error) { setNotice(error instanceof Error ? error.message : String(error)); }
  };
  const continueCase = async () => {
    setNotice("");
    const reason = window.prompt(t("order.continueAsk"))?.trim();
    if (!reason) return;
    try {
      await apiJson(`/cases/${caseId}/continue-cancelled-order`, { method: "POST", body: JSON.stringify({ reason }) });
      setCancelled(null);
    } catch (error) { setNotice(error instanceof Error ? error.message : String(error)); }
  };
  const archive = async () => {
    setNotice("");
    if (!window.confirm(t("caseTabs.archiveConfirm"))) return;
    try {
      const result: any = await apiJson(`/analyses/${analysisId}/archive`, { method: "POST", body: JSON.stringify({}) });
      setAnalyses((rows) => rows.map((a) => (a.analysis_id === analysisId ? { ...a, archive: result.archive } : a)));
    } catch (error) { setNotice(error instanceof Error ? error.message : String(error)); }
  };
  const onCaseRoute = CASE_ROUTES.some((r) => pathname.startsWith(r)) || (caseId && pathname === `/app/cases/${caseId}`);
  useEffect(() => { showActiveTab("nav.case-tabs"); }, [pathname, caseId]);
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
        <button type="button" className="case-bar-action" aria-pressed={priority === "URGENT"} data-urgent={priority === "URGENT"} disabled={!canGenerateOrEvaluateReports(role)} onClick={changePriority} title={t("caseTabs.priorityHelp")}>{priority === "URGENT" ? t("caseTabs.urgent") : t("caseTabs.markUrgent")}</button>
        {place !== null && <span className="case-bar-note">{t("caseTabs.queuePlace")} {place}</span>}
        {current?.archive ? <span className="case-bar-note" title={t("caseTabs.archivedHelp")}>{t("caseTabs.archived")}</span>
          : ["SUCCEEDED", "CANCELLED", "FAILED"].includes(currentStatus ?? "") && ERASE_ROLES.includes(role) && <button type="button" className="case-bar-action" onClick={archive} title={t("caseTabs.archivedHelp")}>{t("caseTabs.archive")}</button>}
        {notice && <span className="case-bar-note" role="alert">{notice}</span>}
      </div>
      {cancelled && <p className="case-bar-warning" role="alert"><strong>{t("order.cancelledOn")} {cancelled.at ? new Date(cancelled.at).toLocaleString(uiLocale()) : "—"}.</strong> {cancelled.reason && <>{t("order.cancelReason")} <bdi>{cancelled.reason}</bdi>. </>}{t("order.cancelledHelp")} {canGenerateOrEvaluateReports(role) && <button type="button" className="case-bar-action" onClick={() => void continueCase()}>{t("order.continue")}</button>}</p>}
      {current?.gene_panel && <p className="case-bar-panel">{t("caseTabs.onlyPanel")} <bdi>{current.gene_panel.names.join(", ")}</bdi> ({current.gene_panel.gene_count} {t("caseTabs.genes")}). {t("caseTabs.onlyPanelHelp")}</p>}
      {(current?.clinical_changes ?? []).length > 0 && <p className="case-bar-warning" role="status">{t("caseTabs.changed")} {(current?.clinical_changes ?? []).map((c) => t(`caseTabs.changed.${c}` as TranslationKey)).join(", ")}. {t("caseTabs.changedHelp")} <Link href="/app/case/analysis?start=1">{t("caseTabs.changedStart")}</Link></p>}
      {(current?.missing_sources ?? []).length > 0 && <p className="case-bar-warning" role="alert"><strong>{t("caseTabs.withoutSources")} <bdi>{(current?.missing_sources ?? []).join(", ")}</bdi>.</strong> {t("caseTabs.withoutSourcesHelp")}</p>}
      {unfinished && <p className="case-bar-warning" role="status">{t(unfinished)}</p>}
      {change && <p className="case-bar-warning" role="status"><bdi>{change.actor_name ?? t("caseTabs.someone")}</bdi> {t("caseTabs.otherChanged")} ({label(change.event_type)}, {new Date(change.occurred_at!).toLocaleTimeString(uiLocale())}). {t("caseTabs.otherChangedHelp")} <button type="button" className="case-bar-action" onClick={() => window.location.reload()}>{t("caseTabs.showNow")}</button></p>}
      {showsResults && !unfinished && seenUnfinished === analysisId && !!analysisId && <p className="case-bar-warning" role="status">{t("caseTabs.nowFinished")} <button type="button" className="case-bar-action" onClick={() => window.location.reload()}>{t("caseTabs.showResults")}</button></p>}
      <nav className="case-tabs" aria-label={t("caseTabs.label")}>
        {tabs.map(([href, key]) => {
          const active = pathname === href || (href !== `/app/cases/${caseId}` && pathname.startsWith(href));
          return <Link key={href} href={href} className={active ? "active" : undefined} aria-current={active ? "page" : undefined}>{t(key)}</Link>;
        })}
      </nav>
    </div>
  );
}
