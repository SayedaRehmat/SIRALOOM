"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Provenance = { caller_name?: string; caller_version?: string; field_semantic_deviations?: Array<{ namespace?: string; field_id?: string; evidence?: string }> };
type FileRow = { artifact_id: string; filename: string; metadata?: Record<string, unknown> | null };

/** The laboratory director accepts how this caller writes a field: for this file, or for all files of the caller version. */
export function CallerAcceptance({ artifact, onDone }: { artifact: FileRow; onDone: () => void | Promise<void> }) {
  const { t, say } = useLanguage();
  const [role, setRole] = useState<string | null>(null);
  const [sop, setSop] = useState("");
  const [reason, setReason] = useState("");
  const [all, setAll] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { apiJson("/auth/session").then(s => setRole(s?.role ?? "")).catch(() => setRole("")); }, []);
  const caller = ((artifact.metadata?.validation as any)?.caller_provenance ?? {}) as Provenance;
  const named = Boolean(caller.caller_version);
  const decide = async (decision: "ACCEPT" | "REJECT") => {
    setBusy(true); setError("");
    try {
      await apiJson(`/artifacts/${artifact.artifact_id}/caller-semantic-review`, { method: "POST",
        body: JSON.stringify({ decision, sop_reference: sop.trim(), reason: reason.trim(), accept_pipeline: decision === "ACCEPT" && all && named }) });
      await onDone();
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };
  return (
    <div className="ready-callout warning-callout caller-acceptance">
      <strong>{t("callerAcceptance.title")}</strong>
      <p>{artifact.filename} · {[caller.caller_name, caller.caller_version].filter(Boolean).join(" ")}</p>
      <ul>{(caller.field_semantic_deviations ?? []).map((d, i) => <li key={i}><b>{d.namespace}/{d.field_id}</b>: {say(d.evidence ?? "")}</li>)}</ul>
      {role !== null && !["lab_director", "platform_admin"].includes(role) && <p>{t("callerAcceptance.waiting")}</p>}
      {role && ["lab_director", "platform_admin"].includes(role) && <form onSubmit={e => { e.preventDefault(); void decide("ACCEPT"); }}>
        <p>{t("callerAcceptance.explain")}</p>
        <div className="form-grid">
          <label>{t("callerAcceptance.sop")}<input value={sop} onChange={e => setSop(e.target.value)} required maxLength={200} /></label>
          <label>{t("callerAcceptance.reason")}<input value={reason} onChange={e => setReason(e.target.value)} required minLength={10} /></label>
        </div>
        {named && <label className="inline-check"><input type="checkbox" checked={all} onChange={e => setAll(e.target.checked)} /> {t("callerAcceptance.all")}</label>}
        <div className="button-row">
          <button className="primary" type="submit" disabled={busy || !sop.trim() || reason.trim().length < 10}>{t("callerAcceptance.accept")}</button>
          <button className="secondary" type="button" disabled={busy || reason.trim().length < 10} onClick={() => void decide("REJECT")}>{t("callerAcceptance.reject")}</button>
        </div>
      </form>}
      {error && <p className="notice error-notice" role="alert">{error}</p>}
    </div>
  );
}
