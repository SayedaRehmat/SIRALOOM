"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiJson, prettyLabel } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { savedMessage } from "../lib/settings-findings";

type Interval = { strength: string; minimum_score?: number; maximum_score?: number; minimum_inclusive?: boolean; maximum_inclusive?: boolean };
type Values = { minimum_allele_frequency?: number; max_allele_frequency?: number; minimum_allele_number?: number; predictor?: string; intervals?: Interval[] };
type Score = { name: string; installed: boolean; rules: Record<string, { published: Values; quote: string; source: string }> };
type Rules = { id: string | null; approved: boolean; can_manage: boolean; predictor: string; predictors: Score[]; rules: { criterion: string; published: Values; in_use: Values | null; quote: string | null; source: string }[] };

const percent = (value: number) => `${+(value * 100).toFixed(6)} %`;
const interval = (i: Interval) => `${i.minimum_score == null ? "" : `${i.minimum_inclusive === false ? ">" : "≥"} ${i.minimum_score}`}${i.minimum_score != null && i.maximum_score != null ? " … " : ""}${i.maximum_score == null ? "" : `${i.maximum_inclusive === false ? "<" : "≤"} ${i.maximum_score}`}`;

/** The rules for every gene without an expert panel: the published numbers beside their source, approved in one step. */
export function GeneralRules({ onChanged }: { onChanged: () => void }) {
  const { t, say } = useLanguage();
  const [data, setData] = useState<Rules | null>(null);
  const [frequency, setFrequency] = useState("");
  const [alleles, setAlleles] = useState("");
  const [predictor, setPredictor] = useState("");
  const [sop, setSop] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    const result: Rules = await apiJson("/clingen/general-rules");
    const pm2 = result.rules.find(r => r.criterion === "PM2");
    setData(result); setPredictor(result.predictor);
    setFrequency(String(+((pm2?.in_use?.max_allele_frequency ?? pm2?.published.max_allele_frequency ?? 0) * 100).toFixed(6)));
    setAlleles(String(pm2?.in_use?.minimum_allele_number ?? pm2?.published.minimum_allele_number ?? ""));
  }, []);
  useEffect(() => { load().catch(e => setMessage(e instanceof Error ? e.message : String(e))); }, [load]);

  const approve = async (event: FormEvent) => {
    event.preventDefault(); setBusy(true); setMessage("");
    try {
      const result = await apiJson("/clingen/general-rules/approve", { method: "POST", body: JSON.stringify({
        pm2_max_allele_frequency: +(Number(frequency) / 100).toFixed(10), pm2_minimum_allele_number: Number(alleles), predictor, reason: reason.trim(), sop_reference: sop.trim() }) });
      setMessage(savedMessage(t("generalRules.done"), result)); setReason(""); await load(); onChanged();
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };
  if (!data) return message ? <p className="form-message" role="alert">{say(message)}</p> : null;

  const score = data.predictors.find(p => p.name === predictor);
  const rows = data.rules.map(r => ({ ...r, ...(score?.rules[r.criterion] ?? {}) }));
  const words = (v: Values | null) => !v ? "—" : v.intervals
    ? <>{v.predictor}{v.intervals.map(i => <span key={i.strength} style={{ display: "block" }}>{prettyLabel(i.strength)}: <bdi dir="ltr">{interval(i)}</bdi></span>)}</>
    : <><bdi dir="ltr">{v.minimum_allele_frequency != null ? `> ${percent(v.minimum_allele_frequency)}` : v.max_allele_frequency != null ? `≤ ${percent(v.max_allele_frequency)}` : ""}</bdi>{t("common.comma")} {t("generalRules.atLeast")} <bdi dir="ltr">{v.minimum_allele_number}</bdi> {t("generalRules.alleles")}</>;
  return (
    <section className="panel general-rules">
      <h2>{t("generalRules.title")} <span className={`badge ${data.approved ? "success" : "danger"}`}>{t(data.approved ? "specs.approved" : "generalRules.notApproved")}</span></h2>
      <p className="muted">{t("generalRules.lead")}</p>
      {message && <p className="form-message" role="status" style={{ whiteSpace: "pre-line" }}>{say(message)}</p>}
      <form onSubmit={approve}>
        <fieldset className="score-choice"><legend>{t("generalRules.score")}</legend>
          {data.predictors.map(p => <label key={p.name} className="checkbox-row"><input type="radio" name="score" disabled={!data.can_manage} checked={predictor === p.name} onChange={() => setPredictor(p.name)} />
            <span>{p.name} <small className="muted">{t(p.installed ? "generalRules.scoreInstalled" : "generalRules.scoreMissing")}</small></span></label>)}</fieldset>
        <table className="sl-table"><thead><tr><th>{t("generalRules.rule")}</th><th>{t("generalRules.inUse")}</th><th>{t("generalRules.published")}</th><th>{t("generalRules.source")}</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.criterion}>
            <td><strong>{r.criterion}</strong><br /><small className="muted">{t(`generalRules.about.${r.criterion}` as never)}</small></td>
            <td data-label={t("generalRules.inUse")}>{words(r.in_use)}</td>
            <td data-label={t("generalRules.published")}>{r.criterion !== "PM2" ? words(r.published) : <div className="pm2-fields">
              <label>{t("generalRules.pm2Frequency")}<input inputMode="decimal" required disabled={!data.can_manage} value={frequency} onChange={e => setFrequency(e.target.value)} /></label>
              <label>{t("generalRules.pm2Alleles")}<input inputMode="numeric" required pattern="[0-9]+" disabled={!data.can_manage} value={alleles} onChange={e => setAlleles(e.target.value)} /></label></div>}</td>
            <td data-label={t("generalRules.source")}>{r.quote ? <blockquote className="cutoff-quote" dir="ltr">{r.quote}</blockquote> : <p>{t("generalRules.pm2Own")}</p>}<small className="muted" dir="ltr">{r.source}</small></td>
          </tr>)}</tbody></table>
        <p className="muted">{t("generalRules.others")}</p>
        {data.can_manage && <div className="policy-form">
          <label>{t("expertPanels.reason")}<input value={reason} minLength={10} required onChange={e => setReason(e.target.value)} /></label>
          <label>{t("expertPanels.reference")}<input value={sop} required onChange={e => setSop(e.target.value)} /></label>
          <button className={data.approved ? "secondary" : "primary"} disabled={busy}>{t("generalRules.approve")}</button>
        </div>}
      </form>
    </section>
  );
}
