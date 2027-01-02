"use client";

import { useLive } from "../../../../lib/live";
import { useEffect, useState } from "react";
import { apiJson } from "../../../../lib/api-client";
import { qcMetricName } from "../../../../lib/qc-metric";
import { useLanguage } from "../../../../lib/i18n";

type Rule = { metric: string; direction: "MIN" | "MAX" | "RANGE" | "EXACT"; threshold: string; minimum: string; maximum: string; severity: "FAIL" | "WARN" };
type Assay = { id: string; name: string; version: string; assay_type: string; status: string; configuration?: { rules?: Array<Record<string, unknown>> } };

const EMPTY_RULE: Rule = { metric: "", direction: "MIN", threshold: "", minimum: "", maximum: "", severity: "FAIL" };
// Common starting points. The laboratory's own validation decides the final numbers.
const START: Record<string, Array<[string, Rule["direction"], string, Rule["severity"]]>> = {
  WES: [["mean_target_coverage", "MIN", "80", "FAIL"], ["pct_target_bases_20x", "MIN", "95", "FAIL"], ["contamination_pct", "MAX", "2", "FAIL"], ["pct_duplicate_reads", "MAX", "30", "WARN"]],
  WGS: [["mean_genome_coverage", "MIN", "30", "FAIL"], ["pct_genome_bases_20x", "MIN", "90", "FAIL"], ["contamination_pct", "MAX", "2", "FAIL"], ["pct_duplicate_reads", "MAX", "20", "WARN"]],
  PANEL: [["mean_target_coverage", "MIN", "200", "FAIL"], ["pct_target_bases_50x", "MIN", "98", "FAIL"], ["contamination_pct", "MAX", "2", "FAIL"]],
};
const startRules = (type: string): Rule[] => START[type].map(([metric, direction, threshold, severity]) => ({ metric, direction, threshold, severity, minimum: "", maximum: "" }));
const DIRECTIONS: Rule["direction"][] = ["MIN", "MAX", "RANGE", "EXACT"];

/** Assay QC profiles: the technical acceptance criteria a laboratory validated for each assay. */
export default function AssaysPage() {
  const { t, label } = useLanguage();
  const [assays, setAssays] = useState<Assay[]>([]);
  const [name, setName] = useState("");
  const [version, setVersion] = useState("");
  const [assayType, setAssayType] = useState("WES");
  const [rules, setRules] = useState<Rule[]>(startRules("WES"));
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [mayEdit, setMayEdit] = useState<boolean | null>(null);
  useEffect(() => { apiJson("/auth/session").then(s => setMayEdit(["platform_admin", "organization_admin", "lab_director"].includes(s.role))).catch(() => setMayEdit(false)); }, []);

  const load = async () => {
    try { setAssays((await apiJson("/assays")).assays ?? []); } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  useEffect(() => { void load(); }, []);
  useLive(load, 30);

  const update = (index: number, patch: Partial<Rule>) => setRules(rows => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  const save = async (event: React.FormEvent) => {
    event.preventDefault(); setMessage("");
    // An empty limit was read as 0, which every sample passes.
    const bad = rules.find(r => r.metric.trim() && (r.direction === "RANGE" ? [r.minimum, r.maximum] : [r.threshold]).some(v => !v.trim() || !Number.isFinite(Number(v))));
    if (bad) { setMessage(t("assays.numberNeeded").replace("{metric}", qcMetricName(bad.metric.trim(), t))); return; }
    setBusy(true);
    try {
      const payload = rules.filter(r => r.metric.trim()).map(r => r.direction === "RANGE"
        ? { metric: r.metric.trim(), direction: r.direction, minimum: Number(r.minimum), maximum: Number(r.maximum), severity: r.severity }
        : { metric: r.metric.trim(), direction: r.direction, threshold: Number(r.threshold), severity: r.severity });
      await apiJson("/assays", { method: "POST", body: JSON.stringify({ name, version, assay_type: assayType, status: "ACTIVE", configuration: { rules: payload } }) });
      setMessage(t("assays.created")); setName(""); setVersion(""); await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };

  const describe = (rule: Record<string, unknown>) => rule.direction === "RANGE" ? `\u2066${rule.minimum} – ${rule.maximum}\u2069` : `\u2066${rule.direction === "MIN" ? "≥" : rule.direction === "MAX" ? "≤" : "="} ${rule.threshold}\u2069`;

  return (
    <section className="page-stack">
      <header className="page-header"><h1>{t("assays.title")}</h1></header>
      {message && <p className="form-message" role="status">{message}</p>}
      <section className="panel">
        <table className="sl-table">
          <thead><tr><th>{t("assays.name")}</th><th>{t("assays.version")}</th><th>{t("assays.type")}</th><th>{t("assays.rules")}</th><th>{t("assays.status")}</th></tr></thead>
          <tbody>
            {assays.length === 0 && <tr><td colSpan={5} className="muted">{t("assays.none")}</td></tr>}
            {assays.map(a => <tr key={a.id}>
              <td><strong>{a.name}</strong></td><td>{a.version}</td><td>{a.assay_type}</td>
              <td className="wrap">{(a.configuration?.rules ?? []).map((r, i) => <div key={i}>{qcMetricName(String(r.metric), t)} {describe(r)} <span className="muted">· {t("assays.otherwise")}: {label(String(r.severity ?? "FAIL"))}</span></div>)}</td>
              <td>{label(a.status)}</td>
            </tr>)}
          </tbody>
        </table>
      </section>
      {mayEdit === false && <p className="quiet">{t("assays.whoMayEdit")}</p>}
      {mayEdit && <form className="panel assay-form" onSubmit={save}>
        <h3 className="settings-subhead" style={{ marginTop: 0 }}>{t("assays.new")}</h3>
        <p className="quiet">{t("assays.startHelp")}</p>
        <div className="assay-head">
          <label>{t("assays.name")}<input value={name} onChange={e => setName(e.target.value)} required placeholder="Clinical exome" /></label>
          <label>{t("assays.version")}<input value={version} onChange={e => setVersion(e.target.value)} required placeholder="v1.0" /></label>
          <label>{t("assays.type")}<select value={assayType} onChange={e => { setAssayType(e.target.value); setRules(startRules(e.target.value)); }}>{["WES", "WGS", "PANEL"].map(v => <option key={v} value={v}>{v}</option>)}</select></label>
        </div>
        <div className="assay-rules"><table className="sl-table">
          <thead><tr><th>{t("assays.metric")}</th><th>{t("assays.direction")}</th><th>{t("assays.threshold")}</th><th>{t("assays.severity")}</th><th /></tr></thead>
          <tbody>{rules.map((rule, index) => <tr key={index}>
            <td><input aria-label={t("assays.metric")} value={rule.metric} onChange={e => update(index, { metric: e.target.value })} placeholder="mean_target_coverage" />{rule.metric && qcMetricName(rule.metric, t) !== rule.metric && <small className="muted">{qcMetricName(rule.metric, t)}</small>}</td>
            <td><select aria-label={t("assays.direction")} value={rule.direction} onChange={e => update(index, { direction: e.target.value as Rule["direction"] })}>{DIRECTIONS.map(d => <option key={d} value={d}>{t(`assays.dir.${d}` as never)}</option>)}</select></td>
            <td>{rule.direction === "RANGE"
              ? <span className="range-inputs"><input aria-label={t("assays.minimum")} inputMode="decimal" value={rule.minimum} onChange={e => update(index, { minimum: e.target.value })} placeholder={t("assays.minimum")} /><input aria-label={t("assays.maximum")} inputMode="decimal" value={rule.maximum} onChange={e => update(index, { maximum: e.target.value })} placeholder={t("assays.maximum")} /></span>
              : <input aria-label={t("assays.threshold")} inputMode="decimal" value={rule.threshold} onChange={e => update(index, { threshold: e.target.value })} />}</td>
            <td><select aria-label={t("assays.severity")} value={rule.severity} onChange={e => update(index, { severity: e.target.value as Rule["severity"] })}><option value="FAIL">{label("FAIL")}</option><option value="WARN">{label("WARN")}</option></select></td>
            <td><button type="button" className="text-button" onClick={() => setRules(rows => rows.filter((_, i) => i !== index))}>{t("assays.removeRule")}</button></td>
          </tr>)}</tbody>
        </table></div>
        <div className="form-actions">
          <button type="button" className="secondary" onClick={() => setRules(rows => [...rows, { ...EMPTY_RULE }])}>{t("assays.addRule")}</button>
          <button type="submit" className="primary" disabled={busy || !name.trim() || !version.trim() || !rules.some(r => r.metric.trim())}>{t("assays.create")}</button>
        </div>
      </form>}
    </section>
  );
}
