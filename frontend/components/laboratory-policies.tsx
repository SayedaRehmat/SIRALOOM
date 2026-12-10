"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useLanguage } from "../lib/i18n";
import { uiLocale } from "../lib/locale";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;
type Deviation = { field_id: string; status: string };
type Pipeline = { caller_profile_id: string; caller_version: string; accepted_deviations: Deviation[] };
type Policy = {
  policy_id: string; policy_key: string; version: number; status: string; value: any;
  sop_reference: string; reason: string; approved_by: string; approved_at: string | null;
};

const CALLER_PROFILES = ["dragen_snv_germline", "gatk_haplotypecaller", "deepvariant_germline"];
const DEVIATIONS = ["HEADER_DECLARED_PHRED_SCALE"];

export function LaboratoryPolicies({ apiFetch, canEdit }: { apiFetch: ApiFetch; canEdit: boolean }) {
  const { t, label } = useLanguage();
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  const [profile, setProfile] = useState(CALLER_PROFILES[0]);
  const [version, setVersion] = useState("");
  const [deviationField, setDeviationField] = useState("GP");
  const [deviationStatus, setDeviationStatus] = useState(DEVIATIONS[0]);
  const [pipelineSop, setPipelineSop] = useState("");
  const [pipelineReason, setPipelineReason] = useState("");
  const [scopeMode, setScopeMode] = useState("CLINICAL_CANDIDATES");
  const [scopeAf, setScopeAf] = useState("0.05");
  const [scopeSop, setScopeSop] = useState("");
  const [scopeReason, setScopeReason] = useState("");
  const [independentApproval, setIndependentApproval] = useState(false);
  const [independentSignout, setIndependentSignout] = useState(false);
  const [indepSop, setIndepSop] = useState("");
  const [indepReason, setIndepReason] = useState("");
  const [diseaseMode, setDiseaseMode] = useState("REQUIRE_CASE_DISEASE");
  const [diseaseSop, setDiseaseSop] = useState("");
  const [diseaseReason, setDiseaseReason] = useState("");

  const load = useCallback(async () => {
    try { setPolicies(await apiFetch("/laboratory-policies") ?? []); }
    catch (e) { setMessage(e instanceof Error ? e.message : t("policies.loadFailed")); }
  }, [apiFetch, t]);
  useEffect(() => { void load(); }, [load]);

  const active = (key: string) => policies.find((p) => p.policy_key === key && p.status === "ACTIVE");
  const callerPolicy = active("CALLER_PIPELINES");
  const scopePolicy = active("CANDIDATE_SCOPE");
  const independencePolicy = active("REVIEW_INDEPENDENCE");
  const diseasePolicy = active("CLINGEN_DISEASE_CONTEXT");
  useEffect(() => {
    if (diseasePolicy) setDiseaseMode(String(diseasePolicy.value?.mode ?? "REQUIRE_CASE_DISEASE"));
  }, [diseasePolicy]);
  useEffect(() => {
    if (!independencePolicy) return;
    setIndependentApproval(Boolean(independencePolicy.value?.classification_approval));
    setIndependentSignout(Boolean(independencePolicy.value?.report_signout));
  }, [independencePolicy]);
  const pipelines: Pipeline[] = useMemo(() => callerPolicy?.value?.pipelines ?? [], [callerPolicy]);

  useEffect(() => {
    if (!scopePolicy) return;
    setScopeMode(String(scopePolicy.value?.mode ?? "CLINICAL_CANDIDATES"));
    setScopeAf(String(scopePolicy.value?.max_population_frequency ?? "0.05"));
  }, [scopePolicy]);

  async function save(key: string, value: any, sop: string, reason: string) {
    setSaving(true); setMessage("");
    try {
      await apiFetch(`/laboratory-policies/${key}`, { method: "PUT", body: JSON.stringify({ value, sop_reference: sop.trim(), reason: reason.trim() }) });
      setMessage(t("policies.saved"));
      await load();
      return true;
    } catch (e) { setMessage(e instanceof Error ? e.message : t("policies.saveFailed")); return false; }
    finally { setSaving(false); }
  }

  async function addPipeline() {
    if (!version.trim()) { setMessage(t("policies.versionRequired")); return; }
    const next: Pipeline[] = [
      ...pipelines.filter((p) => !(p.caller_profile_id === profile && p.caller_version === version.trim())),
      { caller_profile_id: profile, caller_version: version.trim(),
        accepted_deviations: deviationField.trim() ? [{ field_id: deviationField.trim(), status: deviationStatus }] : [] },
    ];
    if (await save("CALLER_PIPELINES", { pipelines: next }, pipelineSop, pipelineReason)) { setVersion(""); setPipelineReason(""); }
  }

  async function removePipeline(item: Pipeline) {
    const next = pipelines.filter((p) => p !== item);
    if (!next.length) { setMessage(t("policies.lastPipeline")); return; }
    const reason = window.prompt(t("policies.removeReasonPrompt"));
    if (!reason) return;
    await save("CALLER_PIPELINES", { pipelines: next }, callerPolicy?.sop_reference ?? "", reason);
  }

  const sopValid = (sop: string, reason: string) => sop.trim().length > 0 && reason.trim().length >= 10;

  return (
    <section className="panel settings-section policies-panel">
      <div className="panel-head"><h2>{t("policies.title")}</h2></div>
      {message && <p className="notice" role="status">{message}</p>}

      <h3 className="settings-subhead">{t("policies.callerPipelines")}</h3>
      {callerPolicy && <p className="muted">v{callerPolicy.version} · {callerPolicy.sop_reference} · {callerPolicy.approved_at ? new Date(callerPolicy.approved_at).toLocaleString(uiLocale()) : "—"}</p>}
      {pipelines.length ? <table className="sl-table"><thead><tr><th>{t("policies.callerProfile")}</th><th>{t("policies.callerVersion")}</th><th>{t("policies.acceptedDeviations")}</th>{canEdit && <th />}</tr></thead>
        <tbody>{pipelines.map((p) => <tr key={`${p.caller_profile_id}-${p.caller_version}`}>
          <td>{p.caller_profile_id}</td><td>{p.caller_version === "*" ? t("policies.anyVersion") : p.caller_version}</td>
          <td>{p.accepted_deviations.map((d) => `${d.field_id} · ${label(d.status)}`).join(", ") || "—"}</td>
          {canEdit && <td><button className="secondary small" type="button" disabled={saving} onClick={() => void removePipeline(p)}>{t("policies.remove")}</button></td>}
        </tr>)}</tbody></table> : <p className="muted">{t("policies.noPipelines")}</p>}
      {canEdit && <div className="m10-form-grid">
        <label>{t("policies.callerProfile")}<select value={profile} onChange={(e) => setProfile(e.target.value)}>{CALLER_PROFILES.map((p) => <option key={p} value={p}>{p}</option>)}</select></label>
        <label>{t("policies.callerVersion")}<input value={version} onChange={(e) => setVersion(e.target.value)} placeholder="4.2.4 / *" /></label>
        <label>{t("policies.deviationField")}<input value={deviationField} onChange={(e) => setDeviationField(e.target.value.toUpperCase())} placeholder="GP" /></label>
        <label>{t("policies.deviationStatus")}<select value={deviationStatus} onChange={(e) => setDeviationStatus(e.target.value)}>{DEVIATIONS.map((d) => <option key={d} value={d}>{label(d)}</option>)}</select></label>
        <label>{t("policies.sop")}<input value={pipelineSop} onChange={(e) => setPipelineSop(e.target.value)} maxLength={200} placeholder="SOP-BIO-012" /></label>
        <label>{t("policies.reason")}<input value={pipelineReason} onChange={(e) => setPipelineReason(e.target.value)} maxLength={2000} /></label>
        <button type="button" className="primary" disabled={saving || !sopValid(pipelineSop, pipelineReason)} onClick={() => void addPipeline()}>{t("policies.approvePipeline")}</button>
      </div>}

      <h3 className="settings-subhead">{t("policies.candidateScope")}</h3>
      <p className="muted">{scopePolicy ? `v${scopePolicy.version} · ${scopePolicy.sop_reference}` : t("policies.defaultScope")}</p>
      <div className="m10-form-grid">
        <label>{t("policies.scopeMode")}<select value={scopeMode} disabled={!canEdit} onChange={(e) => setScopeMode(e.target.value)}>
          <option value="CLINICAL_CANDIDATES">{t("policies.scopeClinical")}</option>
          <option value="ALL_VARIANTS">{t("policies.scopeAll")}</option>
        </select></label>
        <label>{t("policies.maxAf")}<input inputMode="decimal" value={scopeAf} disabled={!canEdit || scopeMode === "ALL_VARIANTS"} onChange={(e) => setScopeAf(e.target.value)} /></label>
        {canEdit && <>
          <label>{t("policies.sop")}<input value={scopeSop} onChange={(e) => setScopeSop(e.target.value)} maxLength={200} placeholder="SOP-INT-004" /></label>
          <label>{t("policies.reason")}<input value={scopeReason} onChange={(e) => setScopeReason(e.target.value)} maxLength={2000} /></label>
          <button type="button" className="primary" disabled={saving || !sopValid(scopeSop, scopeReason) || !(Number(scopeAf) > 0 && Number(scopeAf) <= 1)}
            onClick={() => void save("CANDIDATE_SCOPE", { mode: scopeMode, max_population_frequency: Number(scopeAf) }, scopeSop, scopeReason).then((ok) => { if (ok) setScopeReason(""); })}>{t("policies.approveScope")}</button>
        </>}
      </div>

      <h3 className="settings-subhead">{t("policies.independence")}</h3>
      <p className="muted">{independencePolicy ? `v${independencePolicy.version} · ${independencePolicy.sop_reference}` : t("policies.independenceDefault")}</p>
      <div className="m10-form-grid">
        <label className="inline"><input type="checkbox" checked={independentApproval} disabled={!canEdit} onChange={(e) => setIndependentApproval(e.target.checked)} />{t("policies.independentApproval")}</label>
        <label className="inline"><input type="checkbox" checked={independentSignout} disabled={!canEdit} onChange={(e) => setIndependentSignout(e.target.checked)} />{t("policies.independentSignout")}</label>
        <span />
        {canEdit && <>
          <label>{t("policies.sop")}<input value={indepSop} onChange={(e) => setIndepSop(e.target.value)} maxLength={200} placeholder="SOP-QA-002" /></label>
          <label>{t("policies.reason")}<input value={indepReason} onChange={(e) => setIndepReason(e.target.value)} maxLength={2000} /></label>
          <button type="button" className="primary" disabled={saving || !sopValid(indepSop, indepReason)}
            onClick={() => void save("REVIEW_INDEPENDENCE", { classification_approval: independentApproval, report_signout: independentSignout }, indepSop, indepReason).then((ok) => { if (ok) setIndepReason(""); })}>{t("policies.approveIndependence")}</button>
        </>}
      </div>

      <h3 className="settings-subhead">{t("policies.diseaseContext")}</h3>
      <p className="muted">{diseasePolicy ? `v${diseasePolicy.version} · ${diseasePolicy.sop_reference}` : t("policies.diseaseContextDefault")}</p>
      <div className="m10-form-grid">
        <label>{t("policies.diseaseContextMode")}<select value={diseaseMode} disabled={!canEdit} onChange={(e) => setDiseaseMode(e.target.value)}>
          <option value="REQUIRE_CASE_DISEASE">{t("policies.diseaseRequire")}</option>
          <option value="ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE">{t("policies.diseaseAssume")}</option>
        </select></label>
        <span />
        <span />
        {canEdit && <>
          <label>{t("policies.sop")}<input value={diseaseSop} onChange={(e) => setDiseaseSop(e.target.value)} maxLength={200} placeholder="SOP-INT-006" /></label>
          <label>{t("policies.reason")}<input value={diseaseReason} onChange={(e) => setDiseaseReason(e.target.value)} maxLength={2000} /></label>
          <button type="button" className="primary" disabled={saving || !sopValid(diseaseSop, diseaseReason)}
            onClick={() => void save("CLINGEN_DISEASE_CONTEXT", { mode: diseaseMode }, diseaseSop, diseaseReason).then((ok) => { if (ok) setDiseaseReason(""); })}>{t("policies.approveDiseaseContext")}</button>
        </>}
      </div>

      {policies.length > 0 && <details style={{ marginTop: 16 }}><summary>{t("policies.history")} ({policies.length})</summary>
        <div className="history-list">{policies.map((p) => <div className="history-row" key={p.policy_id}>
          <span>{p.approved_at ? new Date(p.approved_at).toLocaleString(uiLocale()) : "—"}</span>
          <strong>{p.policy_key} v{p.version} · {label(p.status)}</strong>
          <p>{p.sop_reference} · {p.reason}</p>
        </div>)}</div>
      </details>}
    </section>
  );
}
