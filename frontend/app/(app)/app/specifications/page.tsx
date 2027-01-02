"use client";

import { useLive } from "../../../../lib/live";
import { FormEvent, useEffect, useRef, useState } from "react";
import { apiJson, prettyLabel } from "../../../../lib/api-client";
import { useLanguage } from "../../../../lib/i18n";
import { uiLocale } from "../../../../lib/locale";
import { ExpertPanels } from "../../../../components/expert-panels";
import { GeneralRules } from "../../../../components/general-rules";
import { CutoffPack } from "../../../../components/cutoff-pack";
import { savedMessage } from "../../../../lib/settings-findings";

type Summary = { id: string; specification_id: string; version: string; gene_scope: string[]; validation_status: string; validated_for_automation: boolean; configured_criteria: string[] };
type Citation = { source_type: "SPECIFICATION" | "LABORATORY_POLICY"; quote: string; policy_reference?: string };
type CriterionEntry = { not_applicable?: boolean; strengths?: string[]; specification_text?: { strength?: string; text?: string }[]; instructionsToUse?: string; laboratory_configuration?: { parameters: Record<string, unknown>; citations: Record<string, Citation>; configured_at: string; laboratory_defined_parameters: string[] } } & Record<string, unknown>;
type Detail = Summary & { criteria: Record<string, CriterionEntry>; configurable_criteria: Record<string, string[]> };

// Parameters whose value must be traced to the specification text or a laboratory SOP.
const CITED = new Set(["max_allele_frequency", "minimum_allele_frequency", "minimum_allele_number", "minimum_score", "maximum_score", "lof_mechanism_established", "intervals"]);
const LIST = new Set(["population_codes", "allowed_consequences"]);
// Structured parameters, kept as JSON text while they are edited (graded predictor intervals, calibration provenance).
const JSON_PARAMS = new Set(["intervals", "calibration"]);

class NotANumber extends Error {}

function parseValue(name: string, raw: string): unknown {
  if (JSON_PARAMS.has(name)) return JSON.parse(raw);
  if (LIST.has(name)) return raw.split(/[\s,;]+/).filter(Boolean);
  if (name === "lof_mechanism_established") return raw === "true";
  if (CITED.has(name)) {
    // "2,000" was read as 2, and "0,01" as nothing.
    if (!(name === "minimum_allele_number" ? /^\d+$/.test(raw) : Number.isFinite(Number(raw)))) throw new NotANumber(name);
    return Number(raw);
  }
  return raw;
}

const CHOICES: Record<string, string[]> = {
  comparison: ["GREATER_THAN", "GREATER_THAN_OR_EQUAL"], upper_comparison: ["LESS_THAN", "LESS_THAN_OR_EQUAL"],
  population_level: ["GROUP_MAXIMUM", "FILTERING_AF", "GLOBAL", "ANCESTRY"], strength: ["SUPPORTING", "MODERATE", "STRONG", "VERY_STRONG"], lof_mechanism_established: ["true"],
};
const CALIBRATION = ["calibration_id", "model_version", "validation_dataset", "calibration_reference"];
type Interval = { strength: string; minimum_score?: number; maximum_score?: number; minimum_inclusive?: boolean; maximum_inclusive?: boolean };
const read = <T,>(raw: string, empty: T): T => { try { return raw.trim() ? JSON.parse(raw) as T : empty; } catch { return empty; } };

function CalibrationFields({ value, onChange }: { value: string; onChange: (raw: string) => void }) {
  const v = read<Record<string, string>>(value, {});
  const set = (key: string, text: string) => { const next = { ...v, [key]: text }; onChange(CALIBRATION.some(k => next[k]) ? JSON.stringify(next) : ""); };
  return <>{CALIBRATION.map(key => <label key={key}>{prettyLabel(key)}<input value={v[key] ?? ""} onChange={e => set(key, e.target.value)} /></label>)}</>;
}

function IntervalFields({ value, onChange }: { value: string; onChange: (raw: string) => void }) {
  const { t } = useLanguage();
  const rows = read<Interval[]>(value, []);
  const save = (next: Interval[]) => onChange(next.length ? JSON.stringify(next) : "");
  const set = (at: number, change: Partial<Interval>) => save(rows.map((r, i) => i === at ? JSON.parse(JSON.stringify({ ...r, ...change })) : r));
  const number = (raw: string) => raw === "" || !Number.isFinite(Number(raw)) ? undefined : Number(raw);
  return <><strong>{prettyLabel("intervals")}</strong>{rows.length > 0 && <table className="sl-table"><thead><tr><th>{prettyLabel("strength")}</th><th>{t("specs.from")}</th><th>{t("specs.to")}</th><th /></tr></thead><tbody>
    {rows.map((r, i) => <tr key={i}>
      <td><select aria-label={prettyLabel("strength")} value={r.strength} onChange={e => set(i, { strength: e.target.value })}>{CHOICES.strength.map(c => <option key={c} value={c}>{prettyLabel(c)}</option>)}</select></td>
      <td><select aria-label={t("specs.from")} value={r.minimum_inclusive === false ? ">" : "≥"} onChange={e => set(i, { minimum_inclusive: e.target.value === "≥" })}><option>≥</option><option>&gt;</option></select>
        <input aria-label={t("specs.from")} type="number" step="any" value={r.minimum_score ?? ""} onChange={e => set(i, { minimum_score: number(e.target.value) })} /></td>
      <td><select aria-label={t("specs.to")} value={r.maximum_inclusive === false ? "<" : "≤"} onChange={e => set(i, { maximum_inclusive: e.target.value === "≤" })}><option>≤</option><option>&lt;</option></select>
        <input aria-label={t("specs.to")} type="number" step="any" value={r.maximum_score ?? ""} onChange={e => set(i, { maximum_score: number(e.target.value) })} /></td>
      <td><button type="button" className="text-button" onClick={() => save(rows.filter((_, k) => k !== i))}>{t("policies.remove")}</button></td></tr>)}
  </tbody></table>}<button type="button" className="secondary small" onClick={() => save([...rows, { strength: "SUPPORTING", minimum_inclusive: true, maximum_inclusive: false }])}>{t("specs.addInterval")}</button></>;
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
    } catch (e) { setError(e instanceof NotANumber ? t("assays.numberNeeded").replace("{metric}", prettyLabel(e.message)) : t("specs.invalidJson")); return; }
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
      {existing && <p className="form-hint">{t("specs.configured")}: {new Date(existing.configured_at).toLocaleString(uiLocale())}{existing.laboratory_defined_parameters.length ? ` · ${t("specs.laboratoryDefined")}: ${existing.laboratory_defined_parameters.map(prettyLabel).join(", ")}` : ""}</p>}
      {params.map(p => (
        <fieldset key={p}>
          {p === "intervals" ? <IntervalFields value={values[p] ?? ""} onChange={raw => setValues({ ...values, [p]: raw })} />
            : p === "calibration" ? <CalibrationFields value={values[p] ?? ""} onChange={raw => setValues({ ...values, [p]: raw })} />
            : <label>{prettyLabel(p)}{CHOICES[p]
              ? <select value={values[p] ?? ""} onChange={e => setValues({ ...values, [p]: e.target.value })}><option value="">—</option>{(p === "comparison" && code === "PM2" ? CHOICES.upper_comparison : CHOICES[p]).map(c => <option key={c} value={c}>{c === "true" ? t("specs.yes") : prettyLabel(c)}</option>)}</select>
              : <input value={values[p] ?? ""} onChange={e => setValues({ ...values, [p]: e.target.value })} />}</label>}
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
  const [generalChanges, setGeneralChanges] = useState(0);

  const [applied, setApplied] = useState("");  // the filter in use, not the letters being typed
  const load = async (filter = gene) => { setApplied(filter); setSpecs(await apiJson(`/clingen/specifications${filter ? `?gene=${encodeURIComponent(filter)}` : ""}`)); };
  const opened = useRef<HTMLHeadingElement>(null);
  // The details stand below the list: without this, "Open" seemed to do nothing.
  const open = async (id: string) => { if (selected?.id !== id) setApprovalReason(""); setSelected(await apiJson(`/clingen/specifications/${id}`)); window.setTimeout(() => opened.current?.scrollIntoView({ block: "start", behavior: "smooth" }), 60); };
  useEffect(() => { load("").catch(e => setMessage(e instanceof Error ? e.message : String(e))); }, []);
  useLive(() => load(applied).catch(() => undefined), 30);

  const saved = async (text: string) => { setMessage(text); if (selected) setSelected(await apiJson(`/clingen/specifications/${selected.id}`)); await load(); setGeneralChanges(n => n + 1); };
  const reapprove = async (event: FormEvent) => {
    event.preventDefault();
    if (!selected) return;
    try {
      await apiJson(`/clingen/specifications/${selected.id}/validate`, { method: "POST", body: JSON.stringify({ reason: approvalReason, validation_reference: selected.specification_id }) });
      setMessage(`${selected.specification_id}: ${t("specs.approved")}`); await open(selected.id); await load(); setGeneralChanges(n => n + 1);
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  return (
    <section className="page-stack">
      <header className="page-header"><div className="section-kicker">{t("specs.kicker")}</div><h1>{t("nav.specifications")}</h1><p>{t("specs.lead")}</p></header>
      {message && <p className="form-message" role="status" style={{ whiteSpace: "pre-line" }}>{message}</p>}
      <GeneralRules key={`general-${generalChanges}`} onChanged={() => { setSelected(null); void load(); }} />
      <ExpertPanels onChanged={() => { setChanges(n => n + 1); void load(); }} />
      <section className="panel">
      <h2>{t("specs.allTitle")}</h2>
      <form className="spec-filter" onSubmit={e => { e.preventDefault(); setSelected(null); load().catch(err => setMessage(err instanceof Error ? err.message : String(err))); }}>
        <label>{t("specs.gene")}<input value={gene} onChange={e => setGene(e.target.value)} placeholder="PAH" /></label>
        <button className="button">{t("specs.filter")}</button>
      </form>
      <div className="spec-list"><table className="sl-table">
        <thead><tr><th>{t("specs.title")}</th><th>{t("specs.gene")}</th><th>{t("specs.status")}</th><th>{t("specs.configured")}</th><th /></tr></thead>
        <tbody>
          {specs.length === 0 && <tr><td colSpan={5}>{applied ? t("specs.noneForGene").replace("{gene}", applied) : t("specs.none")}</td></tr>}
          {specs.map(s => (
            <tr key={s.id}>
              <td>{s.specification_id} v{s.version}</td>
              <td>{s.gene_scope.join(", ") === "*" ? t("specs.allOtherGenes") : s.gene_scope.join(", ")}</td>
              <td>{s.validated_for_automation ? t("specs.approved") : prettyLabel(s.validation_status)}</td>
              <td>{s.configured_criteria.join(", ") || "—"}</td>
              <td><button className="button secondary" type="button" onClick={() => open(s.id).catch(e => setMessage(e instanceof Error ? e.message : String(e)))}>{t("specs.select")}</button></td>
            </tr>
          ))}
        </tbody>
      </table></div>
      </section>
      {selected && (
        <>
          <h2 ref={opened} tabIndex={-1}>{selected.specification_id} v{selected.version} · {selected.gene_scope.join(", ")}</h2>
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
      <CutoffPack key={changes} onApplied={() => void load()} />
    </section>
  );
}
