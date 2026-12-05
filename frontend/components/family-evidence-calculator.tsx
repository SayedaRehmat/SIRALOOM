"use client";

import { useState } from "react";
import { apiJson, prettyLabel } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Row = { proband_id: string; a: string; b: boolean };
const CONSISTENCY = ["HIGHLY_SPECIFIC", "CONSISTENT_NOT_SPECIFIC", "CONSISTENT_NOT_SPECIFIC_HIGH_HETEROGENEITY", "NOT_CONSISTENT"];
const OTHER_ALLELE = ["PATHOGENIC", "LIKELY_PATHOGENIC", "HOMOZYGOUS", "VUS"];

/** ClinGen SVI family-evidence calculators (PS2/PM6 v1.1, PM3 v1.0). Suggests a strength for the reviewer. */
export function FamilyEvidenceCalculator({ onUse }: { onUse: (criterion: string, strength: string, rationale: string) => void }) {
  const { t } = useLanguage();
  const [criterion, setCriterion] = useState<"PS2" | "PM6" | "PM3">("PS2");
  const [rows, setRows] = useState<Row[]>([{ proband_id: "proband-1", a: CONSISTENCY[0], b: true }]);
  const [recessive, setRecessive] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");
  const isPm3 = criterion === "PM3";

  const switchTo = (next: "PS2" | "PM6" | "PM3") => {
    setCriterion(next); setResult(null);
    setRows([{ proband_id: "proband-1", a: next === "PM3" ? OTHER_ALLELE[0] : CONSISTENCY[0], b: true }]);
  };
  const calculate = async () => {
    setError("");
    try {
      const body = isPm3
        ? { observations: rows.map(r => ({ proband_id: r.proband_id, other_allele: r.a, phase_confirmed: r.b })) }
        : { criterion, autosomal_recessive_without_second_variant: recessive,
            observations: rows.map(r => ({ proband_id: r.proband_id, phenotypic_consistency: r.a, parental_relationships_confirmed: r.b })) };
      setResult(await apiJson(isPm3 ? "/acmg/family-evidence/in-trans" : "/acmg/family-evidence/de-novo", { method: "POST", body: JSON.stringify(body) }));
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
  };
  const update = (i: number, patch: Partial<Row>) => setRows(v => v.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  return (
    <section className="clinical-section">
      <div className="section-kicker">{t("family.kicker")}</div>
      <div className="panel-head"><h3>{t("family.title")}</h3>
        <select value={criterion} onChange={e => switchTo(e.target.value as any)}><option>PS2</option><option>PM6</option><option>PM3</option></select></div>
      <p><small>{isPm3 ? t("family.pm3Help") : t("family.denovoHelp")}</small></p>
      <div className="table-scroll"><table className="data-table"><thead><tr><th>{t("family.proband")}</th><th>{isPm3 ? t("family.otherAllele") : t("family.phenotype")}</th><th>{isPm3 ? t("family.phaseConfirmed") : t("family.parentageConfirmed")}</th><th /></tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>
          <td><input value={r.proband_id} onChange={e => update(i, { proband_id: e.target.value })} /></td>
          <td><select value={r.a} onChange={e => update(i, { a: e.target.value })}>{(isPm3 ? OTHER_ALLELE : CONSISTENCY).map(o => <option key={o} value={o}>{prettyLabel(o)}</option>)}</select></td>
          <td><input type="checkbox" checked={r.b} onChange={e => update(i, { b: e.target.checked })} /></td>
          <td><button className="ghost danger-text" type="button" onClick={() => setRows(v => v.filter((_, j) => j !== i))}>×</button></td></tr>)}</tbody></table></div>
      <div className="mini-actions">
        <button className="ghost" type="button" onClick={() => setRows(v => [...v, { proband_id: `proband-${v.length + 1}`, a: isPm3 ? OTHER_ALLELE[0] : CONSISTENCY[0], b: true }])}>{t("family.addProband")}</button>
        {!isPm3 && <label className="inline"><input type="checkbox" checked={recessive} onChange={e => setRecessive(e.target.checked)} /> {t("family.recessive")}</label>}
        <button className="button" type="button" onClick={() => void calculate()}>{t("family.calculate")}</button>
      </div>
      {error && <p className="form-message" role="alert">{error}</p>}
      {result && <div className="points-summary">
        <div className="points-head"><strong>{result.criterion}: {result.points} {t("family.points")}</strong>
          <span className="badge active">{result.suggested_strength ? prettyLabel(result.suggested_strength) : t("family.notMet")}</span></div>
        <small>{result.recommendation}{result.notes?.length ? ` · ${result.notes.join(" · ")}` : ""}</small>
        {result.suggested_strength && <div className="mini-actions"><button className="ghost" type="button"
          onClick={() => onUse(result.criterion, result.suggested_strength, `${result.recommendation}: ${result.points} points from ${result.per_observation.length} proband(s)`)}>{t("family.use")}</button></div>}
      </div>}
    </section>
  );
}
