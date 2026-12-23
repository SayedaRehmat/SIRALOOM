"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiJson, prettyLabel } from "../../../../lib/api-client";
import { useLanguage } from "../../../../lib/i18n";
import { uiLocale } from "../../../../lib/locale";
import { ExpertPanels } from "../../../../components/expert-panels";
import { CutoffPack } from "../../../../components/cutoff-pack";
import { savedMessage } from "../../../../lib/settings-findings";

type Summary = { id: string; specification_id: string; version: string; gene_scope: string[]; validation_status: string; validated_for_automation: boolean; configured_criteria: string[] };
type Citation = { source_type: "SPECIFICATION" | "LABORATORY_POLICY"; quote: string; policy_reference?: string };
type CriterionEntry = { not_applicable?: boolean; strengths?: string[]; specification_text?: { strength?: string; text?: string }[]; instructionsToUse?: string; laboratory_configuration?: { parameters: Record<string, unknown>; citations: Record<string, Citation>; configured_at: string; laboratory_defined_parameters: string[] } } & Record<string, unknown>;
type Detail = Summary & { criteria: Record<string, CriterionEntry>; configurable_criteria: Record<string, string[]> };

// Parameters whose value must be traced to the specification text or a laboratory SOP.
const CITED = new Set(["max_allele_frequency", "minimum_allele_frequency", "minimum_allele_number", "minimum_score", "maximum_score", "lof_mechanism_established", "intervals"]);
const LIST = new Set(["population_codes", "allowed_consequences"]);
// Structured parameters entered as JSON (graded predictor intervals, calibration provenance).
const JSON_PARAMS = new Set(["intervals", "calibration"]);
const JSON_EXAMPLES: Record<string, string> = {
  intervals: '[{"strength": "SUPPORTING", "minimum_score": 0.644, "maximum_score": 0.773, "maximum_inclusive": false}]',
  calibration: '{"calibration_id": "", "model_version": "", "validation_dataset": "", "calibration_reference": ""}',
};

function parseValue(name: string, raw: string): unknown {
  if (JSON_PARAMS.has(name)) return JSON.parse(raw);
  if (LIST.has(name)) return raw.split(/[\s,;]+/).filter(Boolean);
  if (name === "lof_mechanism_established") return raw === "true";
  if (CITED.has(name)) return name === "minimum_allele_number" ? Number.parseInt(raw, 10) : Number(raw);
  return raw;
}

function CriterionForm({ spec, code, onSaved }: { spec: Detail; code: string; onSaved: (message: string) => void }) {
  const { t } = useLanguage();
  const entry = spec.criteria[code];
  const existing = entry.laboratory_configuration;
  const params = spec.configurable_criteria[code] ?? [];
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(params.map(p => [p, existing?.parameters?.[p] == null ? "" : JSON_PARAMS.has(p) ? JSON.stringify(existing.parameters[p]) : Array.isArray(existing.parameters[p]) ? (existing.parameters[p] as string[]).join(", ") : String(existing.parameters[p])])));
  const [citations, setCitations] = useState<Record<string, Citation>>(() => Object.fromEntries(params.filter(p => CITED.has(p)).map(p => [p, existing?.citations?.[p] ?? { source_type: "SPECIFICATION", quote: "", policy_reference: "" }])));
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  const save = async (event: FormEvent) => {
    event.preventDefault(); setError("");
    let parameters: Record<string, unknown>;
    try {
      parameters = Object.fromEntries(Object.entries(values).filter(([, v]) => v.trim() !== "").map(([k, v]) => [k, parseValue(k, v.trim())]));
    } catch { setError(t("specs.invalidJson")); return; }
    const cited = Object.fromEntries(Object.entries(citations).filter(([k]) => k in parameters));
    try {
      const result = await apiJson(`/clingen/specifications/${spec.id}/criteria/${code}/configuration`, { method: "PUT", body: JSON.stringify({ parameters, citations: cited, reason }) });
      onSaved(savedMessage(`${code}: ${t("specs.saved")}`, result));
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
  };

  return (
    <form className="panel" onSubmit={save}>
      <h3>{code}{entry.strengths?.length ? ` · ${entry.strengths.join(", ")}` : ""}</h3>
      <div className="form-hint"><strong>{t("specs.criterionText")}</strong>
        {(entry.specification_text ?? []).map((item, i) => <blockquote key={i}>{item.strength ? `${item.strength}: ` : ""}{item.text}</blockquote>)}
        {entry.instructionsToUse && <blockquote>{entry.instructionsToUse}</blockquote>}
      </div>
      {existing && <p className="form-hint">{t("specs.configured")}: {new Date(existing.configured_at).toLocaleString(uiLocale())}{existing.laboratory_defined_parameters.length ? ` · ${t("specs.laboratoryDefined")}: ${existing.laboratory_defined_parameters.join(", ")}` : ""}</p>}
      {params.map(p => (
        <fieldset key={p}>
          <label>{prettyLabel(p)}{JSON_PARAMS.has(p)
            ? <textarea rows={3} value={values[p] ?? ""} placeholder={JSON_EXAMPLES[p]} onChange={e => setValues({ ...values, [p]: e.target.value })} />
            : <input value={values[p] ?? ""} onChange={e => setValues({ ...values, [p]: e.target.value })} />}</label>
          {CITED.has(p) && values[p]?.trim() && (
            <>
              <label>{t("specs.sourceType")}<select value={citations[p]?.source_type} onChange={e => setCitations({ ...citations, [p]: { ...citations[p], source_type: e.target.value as Citation["source_type"] } })}>
                <option value="SPECIFICATION">{t("specs.fromSpecification")}</option>
                <option value="LABORATORY_POLICY">{t("specs.fromPolicy")}</option>
              </select></label>
              <label>{t("specs.quote")}<textarea rows={2} value={citations[p]?.quote ?? ""} onChange={e => setCitations({ ...citations, [p]: { ...citations[p], quote: e.target.value } })} required /></label>
              {citations[p]?.source_type === "LABORATORY_POLICY" && <label>{t("specs.policyReference")}<input value={citations[p]?.policy_reference ?? ""} onChange={e => setCitations({ ...citations, [p]: { ...citations[p], policy_reference: e.target.value } })} required /></label>}
            </>
          )}
        </fieldset>
      ))}
      <label>{t("specs.reason")}<input value={reason} onChange={e => setReason(e.target.value)} required /></label>
      {error && <p className="form-message" role="alert">{error}</p>}
      <button className="button">{t("specs.save")}</button>
    </form>
  );
}

export default function SpecificationsPage() {
  const { t } = useLanguage();
  const [specs, setSpecs] = useState<Summary[]>([]);
  const [gene, setGene] = useState("");
  const [selected, setSelected] = useState<Detail | null>(null);
  const [approvalReason, setApprovalReason] = useState("");
  const [message, setMessage] = useState("");
  const [changes, setChanges] = useState(0);

  const load = async (filter = gene) => setSpecs(await apiJson(`/clingen/specifications${filter ? `?gene=${encodeURIComponent(filter)}` : ""}`));
  const open = async (id: string) => setSelected(await apiJson(`/clingen/specifications/${id}`));
  useEffect(() => { load("").catch(e => setMessage(e instanceof Error ? e.message : String(e))); }, []);

  const installGeneral = async () => {
    try {
      const result = await apiJson("/clingen/specifications/general", { method: "POST" });
      setMessage(result.created ? t("specs.generalInstalled") : t("specs.generalExists"));
      await load(""); await open(result.id);
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  const saved = async (text: string) => { setMessage(text); if (selected) await open(selected.id); await load(); };
  const reapprove = async (event: FormEvent) => {
    event.preventDefault();
    if (!selected) return;
    try {
      await apiJson(`/clingen/specifications/${selected.id}/validate`, { method: "POST", body: JSON.stringify({ reason: approvalReason, validation_reference: selected.specification_id }) });
      setMessage(`${selected.specification_id}: ${t("specs.approved")}`); await open(selected.id); await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  return (
    <section className="page-stack">
      <header className="page-header"><div className="section-kicker">{t("specs.kicker")}</div><h1>{t("specs.title")}</h1><p>{t("specs.lead")}</p></header>
      {message && <p className="form-message" role="status" style={{ whiteSpace: "pre-line" }}>{message}</p>}
      <ExpertPanels onChanged={() => { setChanges(n => n + 1); void load(); }} />
      <section className="panel">
      <form className="spec-filter" onSubmit={e => { e.preventDefault(); load().catch(err => setMessage(String(err))); }}>
        <label>{t("specs.gene")}<input value={gene} onChange={e => setGene(e.target.value)} placeholder="PAH" /></label>
        <button className="button">{t("specs.filter")}</button>
      </form>
      <p className="form-hint">{t("specs.generalHelp")}</p>
      <button className="button secondary" type="button" onClick={() => void installGeneral()}>{t("specs.installGeneral")}</button>
      <div className="spec-list"><table className="sl-table">
        <thead><tr><th>{t("specs.title")}</th><th>{t("specs.gene")}</th><th>{t("specs.status")}</th><th>{t("specs.configured")}</th><th /></tr></thead>
        <tbody>
          {specs.length === 0 && <tr><td colSpan={5}>{t("specs.none")}</td></tr>}
          {specs.map(s => (
            <tr key={s.id}>
              <td>{s.specification_id} v{s.version}</td>
              <td>{s.gene_scope.join(", ") === "*" ? t("specs.allOtherGenes") : s.gene_scope.join(", ")}</td>
              <td>{s.validated_for_automation ? t("specs.approved") : prettyLabel(s.validation_status)}</td>
              <td>{s.configured_criteria.join(", ") || "—"}</td>
              <td><button className="button secondary" type="button" onClick={() => open(s.id).catch(e => setMessage(String(e)))}>{t("specs.select")}</button></td>
            </tr>
          ))}
        </tbody>
      </table></div>
      </section>
      <CutoffPack key={changes} onApplied={() => void load()} />
      {selected && (
        <>
          <h2>{selected.specification_id} v{selected.version} · {selected.gene_scope.join(", ")}</h2>
          {!selected.validated_for_automation && (
            <form className="panel" onSubmit={reapprove}>
              <p>{t("specs.reapprovalRequired")}</p>
              <label>{t("specs.reapproveReason")}<input value={approvalReason} onChange={e => setApprovalReason(e.target.value)} required /></label>
              <button className="button">{t("specs.reapprove")}</button>
            </form>
          )}
          <div className="panels-forms">
            {Object.keys(selected.configurable_criteria).filter(code => selected.criteria[code] && !selected.criteria[code].not_applicable).map(code => (
              <CriterionForm key={`${selected.id}-${code}-${selected.criteria[code].laboratory_configuration?.configured_at ?? ""}`} spec={selected} code={code} onSaved={saved} />
            ))}
          </div>
        </>
      )}
    </section>
  );
}
