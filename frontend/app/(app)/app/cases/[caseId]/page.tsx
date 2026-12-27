"use client";

import { useLive } from "../../../../../lib/live";
import { refusalText } from "../../../../../lib/server-text";
import Link from "next/link";
import { CallerAcceptance } from "../../../../../components/caller-acceptance";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { getAccessToken } from "../../../../../lib/auth-client";
import { API_BASE } from "../../../../../lib/api-base";
import { useLanguage } from "../../../../../lib/i18n";
import { canManageCaseAccessRole } from "../../../../../lib/case-access.mjs";
import { uiLocale } from "../../../../../lib/locale";


const LARGE_DOWNLOAD_BYTES = 512 * 1024 * 1024;

type Specimen = { specimen_id: string; specimen_identifier: string; specimen_type?: string | null; status?: string };
type Analysis = { analysis_id: string; status: string; analysis_type?: string; workflow_id?: string; workflow_version?: string; reference_build?: string; analysis_version?: number; created_at?: string };
type CaseRecord = { case_id: string; case_identifier: string; status: string; language?: string; clinical_context?: Record<string, unknown>; created_at?: string; updated_at?: string; specimens?: Specimen[]; analyses?: Analysis[] };
type Artifact = { artifact_id: string; filename: string; artifact_type: string; size_bytes: number; sha256: string; genome_build?: string | null; specimen_id?: string | null; validation_status: string; created_at?: string; metadata?: Record<string, unknown> };
type Report = { report_id: string; analysis_id: string; version: number; status: string; language?: string; report_type?: string; artifact_id?: string | null; signed_artifact_id?: string | null; signed_sha256?: string | null; approved_at?: string | null; created_at?: string | null };
type CaseMember = { user_id: string; email?: string | null; display_name?: string | null; role: string; status: string };
type CaseGrant = { user_id: string; can_read: boolean; can_write: boolean; can_review: boolean };

async function apiFetch(path: string, init?: RequestInit) {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...(init?.headers ?? {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
  });
  const text = await response.text();
  let body: any = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!response.ok) throw new Error(refusalText(body, response.status));
  return body;
}

function formatBytes(value?: number | null) {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return "—";
  if (value < 1024) return `${value} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let amount = value / 1024;
  let unit = 0;
  while (amount >= 1024 && unit < units.length - 1) { amount /= 1024; unit += 1; }
  return `${amount.toFixed(amount >= 100 ? 0 : amount >= 10 ? 1 : 2)} ${units[unit]}`;
}

function formatDate(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString(uiLocale());
}

export default function CaseDossierPage() {
  const { label: pretty } = useLanguage();
  const params = useParams<{ caseId: string }>();
  const caseId = String(params.caseId ?? "");
  const { t } = useLanguage();
  const [record, setRecord] = useState<CaseRecord | null>(null);
  const [openToMembers, setOpenToMembers] = useState(false);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [reports, setReports] = useState<Report[]>([]);
  const [reportError, setReportError] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [canManageCaseAccess, setCanManageCaseAccess] = useState(false);
  const [caseMembers, setCaseMembers] = useState<CaseMember[]>([]);
  const [caseGrants, setCaseGrants] = useState<CaseGrant[]>([]);
  const [accessSaving, setAccessSaving] = useState(false);

  const load = useCallback(async (quiet = false, unseen = false) => {
    if (!caseId) return;
    if (!unseen) { if (quiet) setRefreshing(true); else setLoading(true); setError(""); }
    try {
      const [caseData, fileRows] = await Promise.all([
        apiFetch(`/cases/${caseId}`),
        apiFetch(`/cases/${caseId}/artifacts`),
      ]);
      const analysisRows: Analysis[] = Array.isArray(caseData.analyses) ? caseData.analyses : [];
      // Keep the analysis chosen in the header: replacing it by the latest one showed another analysis than the header named.
      const chosen = window.localStorage.getItem("siraloom.analysis_id") ?? "";
      if (analysisRows[0]?.analysis_id && !analysisRows.some((row) => row.analysis_id === chosen)) window.localStorage.setItem("siraloom.analysis_id", analysisRows[0].analysis_id);
      const reportGroups = await Promise.all(analysisRows.map(async (analysis) => {
        try {
          const result = await apiFetch(`/analyses/${analysis.analysis_id}/reports`);
          return {
            items: (Array.isArray(result?.items) ? result.items : []).map((report: Omit<Report, "analysis_id">) => ({ ...report, analysis_id: analysis.analysis_id })),
            error: "",
          };
        } catch (e) {
          return { items: [], error: e instanceof Error ? e.message : t("caseAccess.reportsLoadFailed") };
        }
      }));
      setRecord(caseData);
      if (caseData?.case_id) { window.localStorage.setItem("siraloom.case_id", caseData.case_id); window.localStorage.setItem("siraloom.case_identifier", caseData.case_identifier ?? ""); window.dispatchEvent(new Event("siraloom-case")); }
      setArtifacts(Array.isArray(fileRows) ? fileRows : []);
      setReports(reportGroups.flatMap(group => group.items));
      setReportError(reportGroups.find(group => group.error)?.error ?? "");
      window.localStorage.setItem("siraloom.case_id", caseData.case_id);
      window.localStorage.setItem("siraloom.case_identifier", caseData.case_identifier);
    } catch (e) {
      if (!unseen) setError(e instanceof Error ? e.message : t("cases.actionFailed"));
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [caseId, t]);

  useEffect(() => { void load(); }, [load]);
  useLive(() => load(true, true), 20);

  const loadCaseAccess = useCallback(async () => {
    if (!caseId) return;
    try {
      const session = await apiFetch("/auth/session");
      apiFetch("/laboratory-policies").then((rows: any[]) => setOpenToMembers(rows.some(p => p.policy_key === "CASE_ACCESS" && p.status === "ACTIVE" && p.value?.mode === "ALL_MEMBERS_BY_ROLE"))).catch(() => undefined);
      const allowed = canManageCaseAccessRole(session?.role);
      setCanManageCaseAccess(allowed);
      if (!allowed) return;
      const [roster, access] = await Promise.all([
        apiFetch("/auth/memberships"),
        apiFetch(`/cases/${caseId}/access`),
      ]);
      setCaseMembers((roster.members ?? []).filter((member: CaseMember) => member.status === "ACTIVE"));
      setCaseGrants((access.items ?? []).filter((grant: CaseGrant & { membership_status?: string }) => grant.membership_status === "ACTIVE"));
    } catch (e) {
      setMessage(e instanceof Error ? e.message : t("caseAccess.loadFailed"));
    }
  }, [caseId]);

  useEffect(() => { void loadCaseAccess(); }, [loadCaseAccess]);

  const saveCaseAccess = async (userId: string, capabilities: CaseGrant | null) => {
    setAccessSaving(true);
    setMessage("");
    try {
      if (capabilities) {
        await apiFetch(`/cases/${caseId}/access/${userId}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ can_read: capabilities.can_read, can_write: capabilities.can_write, can_review: capabilities.can_review }),
        });
      } else {
        await apiFetch(`/cases/${caseId}/access/${userId}`, { method: "DELETE" });
      }
      await loadCaseAccess();
      setMessage(capabilities ? t("caseAccess.updated") : t("caseAccess.revoked"));
    } catch (e) {
      setMessage(e instanceof Error ? e.message : t("caseAccess.updateFailed"));
    } finally {
      setAccessSaving(false);
    }
  };

  const selectAnalysis = (analysis: Analysis) => {
    if (!record) return;
    window.localStorage.setItem("siraloom.case_id", record.case_id);
    window.localStorage.setItem("siraloom.case_identifier", record.case_identifier);
    window.localStorage.setItem("siraloom.analysis_id", analysis.analysis_id);
  };

  const downloadArtifact = async (artifact: Artifact) => {
    setDownloadingId(artifact.artifact_id);
    setMessage("");
    try {
      const token = await getAccessToken();
      const response = await fetch(`${API_BASE}/artifacts/${artifact.artifact_id}/download`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!response.ok) {
        const body = await response.text();
        let parsed: any = null;
        try { parsed = body ? JSON.parse(body) : null; } catch {}
        throw new Error(refusalText(parsed, response.status));
      }
      const picker = (window as any).showSaveFilePicker as undefined | ((options: any) => Promise<any>);
      let handle: any = null;
      if (response.body && picker) {
        try { handle = await picker({ suggestedName: artifact.filename }); }
        catch (e) {
          // The person closed the save window: nothing to report. Any other refusal: the normal download below.
          if ((e as Error)?.name === "AbortError") { await response.body.cancel(); return; }
        }
      }
      if (response.body && handle) {
        const writable = await handle.createWritable();
        const reader = response.body.getReader();
        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            await writable.write(value);
          }
          await writable.close();
        } catch (e) {
          await writable.abort?.();
          throw e;
        }
      } else {
        if (artifact.size_bytes > LARGE_DOWNLOAD_BYTES) {
          await response.body?.cancel();
          throw new Error(t("cases.dossierLargeDownloadRequiresStreaming"));
        }
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = artifact.filename;
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
      setMessage(t("cases.dossierDownloadComplete"));
    } catch (e) {
      setMessage(e instanceof Error ? e.message : t("workspace.downloadFailed"));
    } finally {
      setDownloadingId(null);
    }
  };

  if (loading) return <div className="case-dossier-page"><div className="empty"><strong>{t("session.checking")}</strong></div></div>;

  if (!record) return (
    <div className="case-dossier-page">
      <div className="page-heading"><div><p className="eyebrow">{t("cases.registry")}</p><h1>{t("cases.dossierTitle")}</h1></div><Link className="secondary link-button" href="/app/cases">{t("cases.back")}</Link></div>
      <div className="notice error-notice" role="alert">{error || t("cases.dossierNotFound")}</div>
    </div>
  );

  const analyses = record.analyses ?? [];
  const clinicalContext = record.clinical_context ?? {};
  const patient = ((clinicalContext as any).patient ?? {}) as Record<string, unknown>;
  const stage = String((record as any).stage ?? record.status).toUpperCase();
  const steps: Record<string, [string, string]> = {
    ANALYSING: ["/app/case/analysis", "cases.nextFollow"], NEEDS_ATTENTION: ["/app/case/analysis", "cases.nextProblem"],
    IN_REVIEW: ["/app/triage", "cases.nextReview"], AWAITING_SIGN_OUT: ["/app/reports", "cases.nextSign"], SIGNED: ["/app/reports", "cases.nextReport"],
  };
  const next = steps[stage] ?? (stage === "READY_FOR_ANALYSIS" ? ["/app/case/analysis", "cases.nextStart"] : [`/app/cases?continue=${caseId}`, "cases.nextIntake"]);

  return (
    <div className="case-dossier-page">
      <div className="case-overview-actions">
        <button className="secondary" type="button" onClick={() => void load(true)} disabled={refreshing}>{refreshing ? t("cases.refreshing") : t("cases.refresh")}</button>
      </div>

      {error && <div className="notice error-notice" role="alert">{error}</div>}
      {message && <div className="notice" role="status">{message}</div>}

      {artifacts.filter(item => (item as any).workflow_eligibility === "REVIEW_REQUIRED").map(item => <CallerAcceptance key={item.artifact_id} artifact={item} onDone={() => load(true)} />)}

      <section className="panel case-overview-head">
        <div>
          <h2>{String(patient.full_name ?? record.case_identifier)}</h2>
          <p className="quiet">{[patient.date_of_birth, patient.sex ? pretty(String(patient.sex)) : "", patient.medical_record_number ? `MRN ${patient.medical_record_number}` : ""].filter(Boolean).join(" · ") || t("cases.noPatientDetails")}</p>
          <p><bdi>{String(clinicalContext.indication ?? "—")}</bdi></p>
        </div>
        <div className="case-next">
          <span>{t("cases.stage")}</span><strong>{pretty(stage)}</strong>
          {stage !== "DIRECTOR_ACCEPTANCE" && <Link className="primary link-button" href={next[0]} onClick={() => { if (analyses[0]) selectAnalysis(analyses[0]); }}>{t(next[1] as never)}</Link>}
        </div>
      </section>

      <section className="panel case-dossier-panel">
        <div className="case-dossier-subsection">
          <h3>{t("workspace.specimenSection")}</h3>
          {!record.specimens?.length ? <p className="muted">{t("cases.dossierNoSpecimens")}</p> : <div className="case-dossier-list">
            {record.specimens.map(specimen => <article key={specimen.specimen_id}>
              <div><strong>{specimen.specimen_identifier}</strong><small>{pretty(specimen.specimen_type)}{(specimen as any).metadata?.vcf_sample_name ? ` · ${t("cases.vcfSample")}: ${String((specimen as any).metadata.vcf_sample_name)}` : ""}</small></div>
            </article>)}
          </div>}
        </div>
      </section>

      <section className="panel case-dossier-panel">
        <div className="panel-head"><div><h2>{t("workspace.executionSection")}</h2></div><span className="badge neutral">{analyses.length}</span></div>
        {!analyses.length ? <div className="empty small"><strong>{t("cases.dossierNoAnalyses")}</strong><Link className="primary link-button" href={next[0]}>{t(next[1] as never)}</Link></div> : <div className="case-dossier-list">
          {analyses.map(analysis => <article key={analysis.analysis_id}>
            <div>
              <strong>{pretty(analysis.analysis_type ?? "VARIANT_INTERPRETATION")} · v{analysis.analysis_version ?? 1}</strong>
              <small>{pretty(analysis.status)} · {analysis.reference_build ?? "—"} · {analysis.workflow_id ?? "—"} v{analysis.workflow_version ?? "—"}</small>
              <small>{t("workspace.createdAt")}: {formatDate(analysis.created_at)}</small>
            </div>
            <div className="case-dossier-actions">
              <Link className="secondary link-button" href="/app/workspace" onClick={() => selectAnalysis(analysis)}>{t("cases.openWorkspace")}</Link>
              <Link className="secondary link-button" href="/app/review" onClick={() => selectAnalysis(analysis)}>{t("nav.reviewQueue")}</Link>
              <Link className="secondary link-button" href="/app/reports" onClick={() => selectAnalysis(analysis)}>{t("nav.reports")}</Link>
            </div>
          </article>)}
        </div>}
      </section>

      <section className="panel case-dossier-panel">
        <div className="panel-head"><div><h2>{t("workspace.reportSection")}</h2></div><span className="badge neutral">{reports.length}</span></div>
        {reportError && <div className="notice error-notice" role="status">{t("cases.dossierReportsUnavailable")}: {reportError}</div>}
        {!reports.length && reportError ? <div className="empty small"><strong>{t("cases.dossierReportsUnavailable")}</strong></div> : !reports.length ? <div className="empty small"><strong>{t("cases.dossierNoReports")}</strong><p>{t("cases.dossierReportsLead")}</p></div> : <div className="case-dossier-list">
          {reports.map(report => {
            const reportArtifactId = report.signed_artifact_id ?? report.artifact_id;
            const reportArtifact = reportArtifactId ? artifacts.find(item => item.artifact_id === reportArtifactId) : undefined;
            return <article key={report.report_id}>
              <div>
                <strong>{pretty(report.report_type ?? "CLINICAL_INTERPRETATION")} · v{report.version}</strong>
                <small>{pretty(report.status)} · {report.language === "ar" ? "العربية" : "English"} · <bdi>{formatDate(report.created_at)}</bdi></small>
                {report.signed_sha256 && <details><summary>{t("common.fingerprint")}</summary><code>{report.signed_sha256}</code></details>}
              </div>
              <div className="case-dossier-actions">
                {reportArtifact && <button className="secondary small" type="button" disabled={downloadingId === reportArtifact.artifact_id} onClick={() => void downloadArtifact(reportArtifact)}>{downloadingId === reportArtifact.artifact_id ? t("workspace.downloading") : t("workspace.downloadPdf")}</button>}
                <Link className="secondary link-button" href="/app/reports" onClick={() => {
                  const analysis = analyses.find(item => item.analysis_id === report.analysis_id);
                  if (analysis) selectAnalysis(analysis);
                }}>{t("cases.dossierOpenReports")}</Link>
              </div>
            </article>;
          })}
        </div>}
      </section>

      <details className="panel case-dossier-panel">
        <summary>{t("workspace.files")} ({artifacts.length})</summary><p className="muted">{t("workspace.filesLead")}</p>
        {!artifacts.length ? <div className="empty small"><strong>{t("cases.dossierNoFiles")}</strong></div> : <div className="case-dossier-list">
          {artifacts.map(artifact => {
            const sourceOnlyFormatFields = Array.isArray(artifact.metadata?.source_only_format_fields)
              ? artifact.metadata.source_only_format_fields.filter((field): field is string => typeof field === "string")
              : [];
            const hasSourceOnlyFormatPolicy = artifact.metadata?.source_only_format_fields_policy === "IMMUTABLE_SOURCE_VCF_ONLY";
            return (
              <article key={artifact.artifact_id}>
                <div className="case-dossier-artifact-main">
                  <strong>{artifact.filename}</strong>
                  <small>{pretty(artifact.artifact_type)} · {formatBytes(artifact.size_bytes)} {artifact.artifact_type === "VCF" ? ` · ${pretty(artifact.validation_status)}` : ""}</small>
                  <details><summary>{t("common.fingerprint")}</summary><code>{artifact.sha256}</code></details>
                  <small>{t("cases.build")}: {artifact.genome_build ?? "—"} · {formatDate(artifact.created_at)}</small>
                  {sourceOnlyFormatFields.length > 0 && (
                    <small className="muted">
                      {t("cases.sourceOnlyFormatFields")}: {sourceOnlyFormatFields.join(", ")}
                    </small>
                  )}
                  {hasSourceOnlyFormatPolicy && (
                    <small className="muted">{t("cases.sourceOnlyFormatFieldsPolicy")}</small>
                  )}
                </div>
                <button className="secondary small" type="button" disabled={downloadingId === artifact.artifact_id} onClick={() => void downloadArtifact(artifact)}>{downloadingId === artifact.artifact_id ? t("workspace.downloading") : t("workspace.downloadArtifact")}</button>
              </article>
            );
          })}
        </div>}
      </details>

      {canManageCaseAccess && <section className="panel case-dossier-panel">
        <div className="panel-head"><div><p className="eyebrow">{t("caseAccess.kicker")}</p><h2>{t("caseAccess.title")}</h2></div></div>
        {openToMembers && <p>{t("caseAccess.openToMembers")} <Link href="/app/settings">{t("nav.settings" as never)}</Link></p>}
        {openToMembers ? null : caseMembers.length === 0 ? <p className="muted">{t("caseAccess.noMembers")}</p> : <table className="sl-table">
          <thead><tr><th>{t("caseAccess.member")}</th><th>{t("caseAccess.role")}</th><th>{t("caseAccess.read")}</th><th>{t("caseAccess.write")}</th><th>{t("caseAccess.review")}</th><th /></tr></thead>
          <tbody>{caseMembers.map((member) => {
            const grant = caseGrants.find((item) => item.user_id === member.user_id);
            const defaults = grant ?? { user_id: member.user_id, can_read: false, can_write: false, can_review: false };
            const name = member.display_name || member.email || member.user_id;
            return <tr key={member.user_id}>
              <td>{name}{member.display_name && member.email ? <small className="muted" style={{ display: "block" }}>{member.email}</small> : null}</td><td>{pretty(member.role)}</td>
              <td><input type="checkbox" aria-label={t("caseAccess.read")} checked={defaults.can_read} disabled={accessSaving || defaults.can_write || defaults.can_review} onChange={(event) => void saveCaseAccess(member.user_id, { ...defaults, can_read: event.target.checked })} /></td>
              <td><input type="checkbox" aria-label={t("caseAccess.write")} checked={defaults.can_write} disabled={accessSaving} onChange={(event) => void saveCaseAccess(member.user_id, { ...defaults, can_read: defaults.can_read || event.target.checked, can_write: event.target.checked })} /></td>
              <td><input type="checkbox" aria-label={t("caseAccess.review")} checked={defaults.can_review} disabled={accessSaving} onChange={(event) => void saveCaseAccess(member.user_id, { ...defaults, can_read: defaults.can_read || event.target.checked, can_review: event.target.checked })} /></td>
              <td>{grant && <button className="secondary small" type="button" disabled={accessSaving} onClick={() => void saveCaseAccess(member.user_id, null)}>{t("caseAccess.revoke")}</button>}</td>
            </tr>;
          })}</tbody></table>}
      </section>}

    </div>
  );
}
