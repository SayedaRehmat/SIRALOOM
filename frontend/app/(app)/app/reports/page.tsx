"use client";

import { SigningPassword, useSessionSecurity } from "../../../../components/signing-password";
import { refusalText } from "../../../../lib/server-text";
import { reportFileName } from "../../../../lib/report-file-name";
import { useEffect, useRef, useState } from "react";
import { getAccessToken } from "../../../../lib/auth-client";
import { API_BASE } from "../../../../lib/api-base";
import { useLanguage } from "../../../../lib/i18n";
import { useAnalysisFinished } from "../../../../lib/analysis-state";
import { isWorkspaceAnalysisReady } from "../../../../lib/workspace-context.mjs";
import { canFinalizeClinicalReports, canGenerateOrEvaluateReports } from "../../../../lib/report-permissions.mjs";
import { uiLocale } from "../../../../lib/locale";



const variantTitle = (d: { variant_id: string; variant?: { gene?: string | null; hgvs_c?: string | null; hgvs_p?: string | null } }) => {
  const v = d.variant;
  if (!v?.gene) return d.variant_id;
  const tail = (x?: string | null) => (x ? String(x).split(":").pop() : "");
  return [v.gene, tail(v.hgvs_c), tail(v.hgvs_p) ? `(${tail(v.hgvs_p)})` : ""].filter(Boolean).join(" ");
};

type Decision = { decision_id: string; variant_id: string; classification_id: string; version: number; status: string; disposition: string; reasons: string[]; review_version: number; reviewed_by?: string | null; approved_at?: string | null; variant?: { gene?: string | null; hgvs_c?: string | null; hgvs_p?: string | null; position?: string | null; classification?: string | null } };
type Report = { report_id: string; version: number; status: string; language: string; report_type: string; artifact_id?: string | null; signed_artifact_id?: string | null; signed_sha256?: string | null; signout_reason?: string | null; approved_by?: string | null; approved_at?: string | null; supersedes_report_id?: string | null; supersedes_version?: number | null; created_at?: string | null };

async function apiFetch(path: string, init?: RequestInit) {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers: { ...(init?.headers ?? {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
  const text = await response.text(); let body: any = null; try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!response.ok) throw new Error(refusalText(body, response.status));
  return body;
}
const badgeClass = (v: string) => ["FINAL", "APPROVED", "REPORT"].includes(v) ? "success" : ["REVIEW", "PROPOSED", "DRAFT"].includes(v) ? "active" : ["DO_NOT_REPORT", "SUPERSEDED"].includes(v) ? "neutral" : "danger";

export default function ReportsPage() {
  const { label: pretty } = useLanguage();
  const [analysisId, setAnalysisId] = useState("");
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [reports, setReports] = useState<Report[]>([]);
  const [complete, setComplete] = useState(false);
  const [blockers, setBlockers] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  // The buttons further down answer here; without this the reader sees nothing happen.
  const messageBox = useRef<HTMLDivElement>(null);
  useEffect(() => { if (message) messageBox.current?.scrollIntoView({ block: "center" }); }, [message]);
  const [reason, setReason] = useState("");
  const [reportType, setReportType] = useState("CLINICAL_INTERPRETATION");
  const { language, t, say } = useLanguage();
  const finished = useAnalysisFinished();
  const [selected, setSelected] = useState<Decision | null>(null);
  const [disposition, setDisposition] = useState("REPORT");
  const [loadedAnalysisId, setLoadedAnalysisId] = useState("");
  const [sessionRole, setSessionRole] = useState<string | null>(null);
  const [roleResolved, setRoleResolved] = useState(false);
  const analysisIdRef = useRef(analysisId);
  const loadRequest = useRef(0);
  const selectedId = useRef(""); selectedId.current = selected?.decision_id ?? "";
  analysisIdRef.current = analysisId;

  useEffect(() => {
    let active = true;
    apiFetch("/auth/session").then((session) => {
      if (active) setSessionRole(typeof session?.role === "string" ? session.role : null);
    }).catch(() => {
      if (active) setSessionRole(null);
    }).finally(() => {
      if (active) setRoleResolved(true);
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let cancelled = false;
    const bootstrapAnalysis = async () => {
      const caseId = window.localStorage.getItem("siraloom.case_id") ?? "";
      const storedAnalysis = window.localStorage.getItem("siraloom.analysis_id") ?? "";
      try {
        if (caseId) {
          const caseData = await apiFetch(`/cases/${caseId}`);
          if (cancelled || analysisIdRef.current) return;
          const availableAnalyses = Array.isArray(caseData?.analyses) ? caseData.analyses : [];
          const requestedAnalysis = availableAnalyses.find((item: any) => String(item.analysis_id) === storedAnalysis) ?? availableAnalyses[0] ?? null;
          if (requestedAnalysis?.analysis_id) {
            const id = String(requestedAnalysis.analysis_id);
            setAnalysisId(id);
            window.localStorage.setItem("siraloom.analysis_id", id);
          } else {
            setAnalysisId("");
            window.localStorage.removeItem("siraloom.analysis_id");
          }
          return;
        }
      } catch (e) {
        if (!cancelled) setMessage(e instanceof Error ? e.message : t("reports.messageLoadCase"));
      }
      if (!cancelled && !analysisIdRef.current && storedAnalysis) setAnalysisId(storedAnalysis);
    };
    bootstrapAnalysis();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!loadedAnalysisId || loadedAnalysisId !== analysisId) { setBlockers([]); return; }
    let live = true; let timer = 0;
    apiFetch(`/analyses/${loadedAnalysisId}/report-readiness?report_type=${reportType}`).then(d => {
      if (!live) return;
      const open: string[] = d.open_points ?? [];
      setBlockers(open);
      // The last decision starts the draft in the background: look again until it is there.
      if (open.some(b => b.startsWith("The analysis is still running"))) timer = window.setTimeout(() => { if (live) void loadLater.current(); }, 5000);
    }).catch(() => { if (live) setBlockers([]); });
    return () => { live = false; window.clearTimeout(timer); };
  }, [loadedAnalysisId, analysisId, reportType, decisions]);

  const loadLater = useRef(async (): Promise<unknown> => undefined);
  const load = async () => {
    const requestedAnalysisId = analysisId;
    const request = ++loadRequest.current;
    if (!requestedAnalysisId) {
      setReports([]); setDecisions([]); setSelected(null); setLoadedAnalysisId("");
      setLoading(false);
      setMessage(t("reports.messageAnalysisRequired")); return false;
    }
    setLoadedAnalysisId("");
    setLoading(true); setMessage("");
    try {
      const [r, d] = await Promise.all([apiFetch(`/analyses/${requestedAnalysisId}/reports`), apiFetch(`/analyses/${requestedAnalysisId}/reportability`)]);
      if (request !== loadRequest.current || analysisIdRef.current !== requestedAnalysisId) return;
      setReports(r.items ?? []); setDecisions(d.items ?? []); setComplete(Boolean(d.complete));
      const kept = (d.items ?? []).find((x: Decision) => x.decision_id === selectedId.current);
      const next = kept ?? d.items?.[0] ?? null;
      setSelected(next);
      if (next && (!kept || next.status === "FINAL")) setDisposition(next.disposition);   // the field says what is decided
      setLoadedAnalysisId(requestedAnalysisId);
      return true;
    } catch (e) { if (request === loadRequest.current && analysisIdRef.current === requestedAnalysisId) setMessage(e instanceof Error ? e.message : t("reports.messageLoad")); return false; }
    finally { if (request === loadRequest.current && analysisIdRef.current === requestedAnalysisId) setLoading(false); }
  };

  loadLater.current = async () => { const shown = message; await load(); setMessage(shown); };

  useEffect(() => {
    setLoadedAnalysisId("");
    setSelected(null);
    setReason("");
    setDisposition("REPORT");
    setMessage("");
    if (analysisId) load();
    else { loadRequest.current += 1; setLoading(false); setReports([]); setDecisions([]); }
  }, [analysisId]);

  const evaluate = async () => {
    try { await apiFetch(`/analyses/${analysisId}/reportability/evaluate`, { method: "POST" }); setMessage(await load() ? t("reports.messageEvaluate") : t("reports.messageRefreshFailed")); }
    catch (e) { setMessage(e instanceof Error ? e.message : t("reports.messageErrorEvaluate")); }
  };

  const finalizeDecision = async () => {
    if (!analysisReady || !selected || !reason.trim()) { setMessage(t("reports.messageReason")); return; }
    try {
      await apiFetch(`/reportability/${selected.decision_id}/finalize`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ disposition, expected_version: selected.review_version, reason: reason.trim() }) });
      setReason(""); setMessage(await load() ? t("reports.messageFinalized") : t("reports.messageRefreshFailed"));
    } catch (e) { setMessage(e instanceof Error ? e.message : t("reports.finalizeFailed")); }
  };

  const [comment, setComment] = useState("");
  // A second click while the first one works made a second draft, or hid "signed" behind a refusal.
  const working = useRef(false);
  const [acting, setActing] = useState(false);
  const once = async (work: () => Promise<void>) => { if (working.current) return; working.current = true; setActing(true); try { await work(); } finally { working.current = false; setActing(false); } };
  const generate = async () => {
    try { await apiFetch(`/analyses/${analysisId}/reports`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ report_type: reportType, language: language === "ar" ? "ar" : "en", include_full_evidence: reportType === "ANALYTICAL", comment: comment.trim() || undefined }) }); setMessage(await load() ? t("reports.messageGenerate") : t("reports.messageRefreshFailed")); }
    catch (e) { setMessage(e instanceof Error ? e.message : t("reports.messageErrorGenerate")); }
  };

  const [signoutReason, setSignoutReason] = useState("");
  const [security] = useSessionSecurity();
  const [signPassword, setSignPassword] = useState("");
  const finalize = async (report: Report) => {
    if (!signoutReason.trim()) { setMessage(t("reports.messageSignoutReason")); return; }
    if (security?.password_at_signing && !signPassword) { setMessage(t("signing.passwordHelp")); return; }
    setMessage(t("reports.signingOut"));
    try { await apiFetch(`/reports/${report.report_id}/finalize`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ expected_version: report.version, reason: signoutReason.trim(), ...(security?.password_at_signing ? { password: signPassword } : {}) }) }); setSignoutReason(""); setSignPassword(""); setMessage(await load() ? t(currentReports.some(r => ["FINAL", "SUPERSEDED"].includes(r.status)) ? "reports.messageFinalize" : "reports.messageSigned") : t("reports.messageRefreshFailed")); }
    catch (e) { setMessage(e instanceof Error ? e.message : t("reports.messageErrorFinalize")); }
  };

  const download = async (artifactId?: string | null, version?: number) => {
    if (!artifactId) return;
    const token = await getAccessToken();
    const response = await fetch(`${API_BASE}/artifacts/${artifactId}/download`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
    if (!response.ok) { setMessage(refusalText(await response.json().catch(() => null), response.status)); return; }
    const blob = await response.blob(); const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = reportFileName(localStorage.getItem("siraloom.case_identifier"), version); a.click(); URL.revokeObjectURL(url);
  };

  const analysisReady = isWorkspaceAnalysisReady(analysisId, loadedAnalysisId);
  // The findings that matter most are decided first.
  const classRank = (d: Decision) => { const i = ["PATHOGENIC", "LIKELY_PATHOGENIC", "VUS", "LIKELY_BENIGN", "BENIGN"].indexOf(String((d.variant as any)?.classification ?? "").toUpperCase()); return i < 0 ? 5 : i; };
  const currentDecisions = analysisReady ? [...decisions].sort((a, b) => classRank(a) - classRank(b)) : [];
  const currentReports = analysisReady ? reports : [];
  const newestDraft = (r: Report) => !currentReports.some(x => x.report_type === r.report_type && x.version > r.version);
  const currentSelection = analysisReady ? selected : null;
  // The server decides: a negative analysis has no decision to make and is signed out like any other.
  const currentReportabilityReady = finished === true && analysisReady && complete;
  const reportableCount = currentDecisions.filter(d => d.status === "FINAL" && d.disposition === "REPORT").length;
  const canEditReports = canGenerateOrEvaluateReports(sessionRole);
  const canSignOutReports = canFinalizeClinicalReports(sessionRole);

  const exportClinVar = async () => {
    try {
      const token = await getAccessToken();
      const response = await fetch(`${API_BASE}/clinvar-submission`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
      if (!response.ok) throw new Error(refusalText(await response.json().catch(() => null), response.status));
      const body = await response.json();
      const url = URL.createObjectURL(new Blob([JSON.stringify(body.submission, null, 2)], { type: "application/json" }));
      const link = document.createElement("a"); link.href = url; link.download = "clinvar-submission.json"; link.click(); URL.revokeObjectURL(url);
      setMessage(`${t("reports.clinvarExported").replace("{n}", String(body.summary?.variants ?? 0))}${body.summary?.skipped?.length ? ` · ${body.summary.skipped.length} ${t("reports.clinvarSkipped")}` : ""}`);
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  return <div className="reports-page">
    <header className="reports-header"><div><p className="eyebrow">{t("reports.eyebrow")}</p><h1>{t("reports.title")}</h1><p className="lead compact">{t("reports.lead")}</p></div></header>
    <section className="panel reports-controls"><div className="control-grid reports-control-grid"><label data-analysis-field>{t("reports.analysisId")}<input value={analysisId} onChange={e => setAnalysisId(e.target.value.trim())} placeholder={t("reports.analysisId")} /></label><label>{t("reports.type")}<select value={reportType} onChange={e => setReportType(e.target.value)}><option value="CLINICAL_INTERPRETATION">{t("reports.clinical")}</option><option value="ANALYTICAL">{t("reports.analytical")}</option></select></label></div><label className="report-comment">{t("reports.comment")}<textarea rows={3} maxLength={8000} value={comment} onChange={e => setComment(e.target.value)} placeholder={t("reports.commentHelp")} /></label><div className="actions-row"><button className="secondary" onClick={load} disabled={loading}>{loading ? t("reports.loading") : t("reports.refresh")}</button><button className="secondary" onClick={evaluate} disabled={!roleResolved||!canEditReports||!analysisReady}>{t("reports.evaluate")}</button><button className="primary" onClick={() => void once(generate)} disabled={acting||!roleResolved||!canEditReports||!analysisReady||!currentReportabilityReady&&reportType!=="ANALYTICAL"&&currentDecisions.length>0}>{t("reports.generate")}</button>{canSignOutReports&&<button className="secondary" onClick={() => void exportClinVar()} title={t("reports.clinvarExportHelp")}>{t("reports.clinvarExport")}</button>}</div>{!roleResolved?<p className="quiet">{t("reports.authorizationChecking")}</p>:!sessionRole?<p className="quiet">{t("reports.authorizationUnavailable")}</p>:!canEditReports?<p className="quiet">{t("reports.writeRoleHelp")}</p>:null}{blockers.length > 0 && !currentReports.some(r => r.status === "FINAL") && <div className="notice todo" role="status"><strong>{t("reports.stillNeeded")}</strong><ul>{blockers.map(b => <li key={b}>{say(b)}</li>)}</ul></div>}{message && <div className="configuration-notice" role="status" ref={messageBox}>{say(message)}</div>}{currentDecisions.some(d=>d.status==="OUTDATED")&&<div className="notice todo" role="status">{t("reports.outdatedHelp")}</div>}</section>

    <div className="reports-grid">
      <section className="panel"><div className="panel-head"><div><div className="section-kicker">{t("reports.section")}</div><h3>{t("reports.decisionCount")}: {currentDecisions.length} · {t("reports.reportableCount")}: {reportableCount}</h3></div><span className={`badge ${currentReportabilityReady ? "success" : "active"}`}>{currentReportabilityReady ? t("reports.finalized") : t(finished === false ? "caseTabs.notReadyShort" : "reports.reviewRequired")}</span></div>
        {!currentDecisions.length ? currentReportabilityReady ? <div className="empty"><strong>{t("reports.negative")}</strong><p>{t("reports.negativeHelp")}</p></div> : <div className="empty"><strong>{t(finished === false ? "caseTabs.listNotReady" : "reports.none")}</strong>{finished !== false && <p>{t("reports.help")}</p>}</div> : <div className="decision-list">{currentDecisions.map(d => <button className={`decision-item ${currentSelection?.decision_id === d.decision_id ? "selected" : ""}`} key={d.decision_id} onClick={() => { if (d.decision_id !== currentSelection?.decision_id) setReason(""); setSelected(d); setDisposition(d.disposition); }}><div><strong>{variantTitle(d)}</strong><small className="muted" style={{ display: "block" }}>{d.variant?.position ?? d.variant_id}{d.variant?.classification ? ` · ${pretty(d.variant.classification)}` : ""}</small></div><div><span className={`badge ${badgeClass(d.status)}`}>{pretty(d.status)}</span><span className={`badge ${badgeClass(d.disposition)}`}>{pretty(d.disposition)}</span></div></button>)}</div>}
      </section>

      <section className="panel"><div className="panel-head"><div><div className="section-kicker">{t("reports.human")}</div><h3>{currentSelection ? t("reports.selectedDecision") : t("reports.selectDecision")}</h3></div></div>{!currentSelection ? <div className="empty"><strong>{t("reports.noSelected")}</strong><p>{t("reports.selectHelp")}</p></div> : <><div className="review-summary-grid"><div><span>{t("reports.variant")}</span><strong>{variantTitle(currentSelection)}</strong><small className="muted">{currentSelection.variant?.position ?? currentSelection.variant_id}</small></div><div><span>{t("reports.disposition")}</span><strong>{pretty(currentSelection.disposition)}</strong></div><div><span>{t("reports.reviewVersion")}</span><strong>{currentSelection.review_version}</strong></div></div><div className="context-section"><div className="section-kicker">{t("reports.policy")}</div><ul>{currentSelection.reasons.map((r, i) => <li key={i}>{say(r)}</li>)}</ul></div><div className="form-grid"><label>{t("reports.finalDisposition")}<select value={disposition} disabled={currentSelection.status !== "PROPOSED"||!canSignOutReports} onChange={e => setDisposition(e.target.value)}><option value="REPORT">{pretty("REPORT")}</option><option value="REVIEW">{pretty("REVIEW")}</option><option value="DO_NOT_REPORT">{pretty("DO_NOT_REPORT")}</option></select></label><label className="span-2">{t("reports.rationale")}<textarea value={reason} disabled={currentSelection.status !== "PROPOSED"||!canSignOutReports} onChange={e => setReason(e.target.value)} rows={4} placeholder={t("reports.rationalePlaceholder")} /></label></div>{currentSelection.status === "PROPOSED"&&canSignOutReports&&<button className="primary" disabled={acting} onClick={() => void once(finalizeDecision)}>{t("reports.finalize")}</button>}{currentSelection.status !== "FINAL"&&roleResolved&&!canSignOutReports&&<p className="quiet">{t(sessionRole?"reports.signoutRoleHelp":"reports.authorizationUnavailable")}</p>}</>}</section>
    </div>

    <section className="panel reports-list-panel"><div className="panel-head"><div><div className="section-kicker">{t("reports.versions")}</div><h3>{t("reports.lineage")}</h3></div></div>{currentReports.some(r => r.status === "DRAFT" && newestDraft(r)) && canSignOutReports && <label className="signout-reason">{t("reports.signoutReason")}<textarea rows={3} value={signoutReason} onChange={e => setSignoutReason(e.target.value)} placeholder={t("reports.signoutReasonPlaceholder")} /></label>}{currentReports.some(r => r.status === "DRAFT" && newestDraft(r)) && canSignOutReports && security?.password_at_signing && <SigningPassword value={signPassword} onChange={setSignPassword} />}{!currentReports.length ? <div className="empty"><strong>{t("reports.noReports")}</strong><p>{t("reports.reportHelp")}</p></div> : <div className="report-version-list">{currentReports.map(r => <article className="report-version" key={r.report_id}><div><strong>{t("reports.versionLabel")} {r.version} · {pretty(r.report_type)}</strong><span>{pretty(r.status)} · {r.language === "bilingual" ? t("language.bilingual") : r.language === "ar" ? "العربية" : "English"} · <bdi>{r.created_at ? new Date(r.created_at).toLocaleString(uiLocale()) : "—"}</bdi></span>{r.signed_sha256 && <small>{t("reports.signedSha")}: {r.signed_sha256}</small>}{r.supersedes_report_id && <small>{t("reports.supersedes")} {t("reports.versionLabel")} {r.supersedes_version ?? "—"}</small>}</div><div className="actions-row"><span className={`badge ${badgeClass(r.status)}`}>{pretty(r.status)}</span>{(r.signed_artifact_id || r.artifact_id) && <button className="secondary" onClick={() => download(r.signed_artifact_id || r.artifact_id, r.version)}>{t("reports.pdf")}</button>}{r.status === "DRAFT"&&newestDraft(r)&&canSignOutReports&&<button className="primary" disabled={acting || !currentReportabilityReady} title={currentReportabilityReady ? undefined : t("reports.signoutWaits")} onClick={() => void once(() => finalize(r))}>{t("reports.signout")}</button>}{r.status === "DRAFT"&&newestDraft(r)&&canSignOutReports&&!currentReportabilityReady&&<small className="quiet">{t("reports.signoutWaits")}</small>}{r.status === "DRAFT"&&!newestDraft(r)&&<small className="quiet">{t("reports.olderDraft")}</small>}{r.status === "DRAFT"&&roleResolved&&!canSignOutReports&&<small className="quiet">{t(sessionRole?"reports.signoutRoleHelp":"reports.authorizationUnavailable")}</small>}</div></article>)}</div>}</section>
<p className="reports-footnote">{t("reports.validationDisclaimer")}</p>
  </div>;
}
