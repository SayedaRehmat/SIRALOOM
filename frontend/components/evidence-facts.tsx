"use client";

import { useLanguage } from "../lib/i18n";
import type { TranslationKey } from "../lib/messages";

type Payload = Record<string, any> | null | undefined;
const SCORES: [string, string][] = [["spliceai", "SpliceAI"], ["revel", "REVEL"], ["alphamissense", "AlphaMissense"], ["cadd_phred", "CADD (PHRED)"]];

/** One line that names what a source says: "Pathogenic · criteria provided, single submitter · GeneDx". */
export function evidenceHeadline(payload: Payload, label: (v: unknown) => string, say: (v: string) => string): string {
  const p = payload ?? {};
  if (p.record_type) return [p.classification && label(p.classification), p.condition, p.submitter ?? p.accession].filter(Boolean).join(" · ");
  if (p.class) return [p.class, p.phenotype].filter(Boolean).join(" · ");
  if (p.disease) return [p.disease, p.classification && label(p.classification)].filter(Boolean).join(" · ");
  if (p.predictors) return SCORES.filter(([k]) => p.predictors[k] != null).map(([k, name]) => `${name} ${p.predictors[k]}`).join(" · ");
  if (p.population_code) return [say(String(p.population_label ?? p.population_code)), p.allele_frequency == null ? null : Number(p.allele_frequency).toExponential(2)].filter(Boolean).join(" · ");
  return "";
}

/** What the source really says about the variant or its gene; without this a card only says that a record exists. */
export function EvidenceFacts({ payload }: { payload: Payload }) {
  const { t, label, say } = useLanguage();
  const p = payload ?? {};
  const rows: [TranslationKey, unknown][] = [];
  if (p.record_type) rows.push(["facts.classification", p.classification && label(p.classification)], ["facts.reviewStatus", p.review_status && say(String(p.review_status))], ["facts.condition", p.condition], ["facts.submitter", p.submitter]);
  else if (p.class) rows.push(["facts.hgmdClass", `${p.class}${p.class_meaning ? ` (${label(p.class_meaning)})` : ""}`], ["facts.condition", p.phenotype], ["facts.rankscore", p.rankscore], ["facts.accession", p.accession]);
  else if (p.disease) rows.push(["facts.disease", p.disease], ["facts.inheritance", p.moi], ["facts.validity", p.classification && label(p.classification)],
    ["facts.diseaseId", p.disease_id ?? (p.omim_phenotype_mim ? `OMIM:${p.omim_phenotype_mim}` : p.mondo_id)], ["facts.panel", p.expert_panel]);
  const scores = SCORES.filter(([key]) => p.predictors?.[key] != null);
  const matches: any[] = Array.isArray(p.patient_comparison?.matching_findings) ? p.patient_comparison.matching_findings : [];
  const seen = [...new Map(matches.map(m => [`${m.patient_hpo_id}-${m.assertion_hpo_id}`, m])).values()];
  const shown = rows.filter(([, value]) => value != null && value !== "");
  if (!shown.length && !scores.length && !p.patient_comparison) return null;
  return <div className="evidence-facts">
    {shown.map(([key, value]) => <div className="context-row" key={key}><span>{t(key)}</span><strong>{String(value)}</strong></div>)}
    {scores.map(([key, name]) => <div className="context-row" key={key}><span>{name}</span><strong>{String(p.predictors[key])}</strong></div>)}
    {p.patient_comparison && <div><strong>{t("facts.matches")}</strong>{seen.length ? <ul>{seen.map(m => <li key={`${m.patient_hpo_id}-${m.assertion_hpo_id}`}>{m.patient_label ?? m.patient_hpo_id}
      {m.assertion_hpo_id !== m.patient_hpo_id && ` ↔ ${m.assertion_label ?? m.assertion_hpo_id}`}{m.frequency && ` · ${t("review.hpoaFrequency")}: ${m.frequency}`}</li>)}</ul> : <p className="quiet">{t(p.patient_comparison.reason==="PINNED_HPO_ONTOLOGY_UNAVAILABLE"?"facts.notCompared":"facts.noMatches")}</p>}</div>}
  </div>;
}

type SourceUse = { resource_id: string; name: string; version?: string; asked: number; answered: number; failed: number; status: string };

/** Per analysis: which source was asked, and how often it had an answer. */
export function SourceUseTable({ rows }: { rows: SourceUse[] }) {
  const { t } = useLanguage();
  if (!rows.length) return null;
  return <details className="preflight-details" open={rows.some(r => r.status !== "USED")}><summary>{t("sourceUse.title")}</summary><p className="muted">{t("sourceUse.help")}</p>
    <div className="table-scroll"><table className="sl-table"><thead><tr><th>{t("sourceUse.source")}</th><th>{t("sourceUse.asked")}</th><th>{t("sourceUse.answered")}</th><th /></tr></thead>
      <tbody>{rows.map(r => <tr key={r.resource_id}><td>{r.name} <small>{r.version}</small></td><td>{r.asked}</td><td>{r.answered}</td>
        <td><span className={`badge ${r.status === "USED" ? "success" : r.status === "FAILED" ? "danger" : "warning"}`}>{t(`sourceUse.${r.status}` as TranslationKey)}</span></td></tr>)}</tbody></table></div></details>;
}
