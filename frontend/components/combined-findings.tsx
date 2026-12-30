"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Side = { analysis_id: string; variant_id: string; place: string; classification: string | null; disposition: string | null };
export type Pair = { gene: string; relation: string; text: string;
  small_variant: Side & { coding_change: string | null; protein_change: string | null; zygosity: string; set_aside: boolean };
  copy_number: Side & { kind: "LOSS" | "GAIN"; name: string | null } };
type Data = { analysis_id: string; other_analysis_id: string | null; items: Pair[] };
const SHOWN = 10;

/** Small variants and copy-number changes in the same gene; loaded again when ``version`` changes. */
export function useCombined(analysisId: string, version: unknown) {
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!analysisId) { setData(null); return; }
    let live = true;
    apiJson<Data>(`/analyses/${analysisId}/combined-findings`).then(d => { if (live) { setData(d); setError(""); } }).catch(e => { if (live) { setData(null); setError((e as Error).message); } });
    return () => { live = false; };
  }, [analysisId, version]);
  return { data: data?.analysis_id === analysisId ? data : null, error };
}

function open(side: Side) {
  window.localStorage.setItem("siraloom.analysis_id", side.analysis_id);
  window.location.href = `/app/review?variant=${side.variant_id}`;
}

function PairRow({ pair }: { pair: Pair }) {
  const { t, say, label } = useLanguage();
  const small = pair.small_variant, cnv = pair.copy_number;
  const state = (side: Side, aside = false) => [side.classification && label(side.classification), aside ? t("combined.aside") : side.disposition && label(side.disposition)].filter(Boolean).join(" · ");
  return <tr><td>{say(pair.text)}</td>
    <td><button type="button" className="secondary small" onClick={() => open(small)}><bdi dir="ltr">{small.coding_change ?? small.place}</bdi></button>{small.protein_change && <small dir="ltr">{small.protein_change}</small>}<small>{state(small, small.set_aside)}</small></td>
    <td><button type="button" className="secondary small" onClick={() => open(cnv)}><bdi dir="ltr">{cnv.place}</bdi></button><small>{t(cnv.kind === "LOSS" ? "cnv.loss" : "cnv.gain")}</small><small>{state(cnv)}</small></td></tr>;
}

function PairTable({ items }: { items: Pair[] }) {
  const { t } = useLanguage();
  const [all, setAll] = useState(false);
  return <><table className="sl-table cnv-table"><thead><tr><th>{t("review.gene")}</th><th>{t("combined.small")}</th><th>{t("cnv.kindCnv")}</th></tr></thead>
    <tbody>{(all ? items : items.slice(0, SHOWN)).map(p => <PairRow key={p.small_variant.variant_id + p.copy_number.variant_id} pair={p} />)}</tbody></table>
    {items.length > SHOWN && <button type="button" className="secondary small" onClick={() => setAll(!all)}>{t(all ? "cnv.fewer" : "combined.all")} ({items.length})</button>}</>;
}

/** The list of the whole case, above the queue. */
export function CombinedFindings({ found: { data, error } }: { found: ReturnType<typeof useCombined> }) {
  const { t } = useLanguage();
  if (error) return <div className="notice error-notice" role="alert">{error}</div>;
  if (!data?.items.length) return null;
  const likely = data.items.some(p => p.relation !== "IN_CIS" && p.relation !== "PHASE_UNKNOWN");
  return <details className="panel combined-findings" open={likely}><summary>{t("combined.title")} <span className="badge warning">{data.items.length}</span></summary>
    <PairTable items={data.items} /><p className="muted">{t("combined.help")}</p></details>;
}

/** What concerns the variant that is open. */
export function CombinedForVariant({ found: { data }, variantId }: { found: ReturnType<typeof useCombined>; variantId: string }) {
  const { t } = useLanguage();
  const items = (data?.items ?? []).filter(p => [p.small_variant.variant_id, p.copy_number.variant_id].includes(variantId));
  if (!items.length) return null;
  const pm3 = items.some(p => (p.relation === "IN_TRANS" || p.relation === "ONLY_COPY") && p.small_variant.variant_id === variantId && ["PATHOGENIC", "LIKELY_PATHOGENIC"].includes(p.copy_number.classification ?? ""));
  return <details className="clinical-section" open><summary className="section-kicker">{t("combined.title")}</summary><PairTable items={items} />
    {items.some(p => p.relation === "PHASE_UNKNOWN") && <p className="muted">{t("combined.phaseHelp")}</p>}
    {pm3 && <p className="notice">{t("combined.pm3")}</p>}</details>;
}

/** On the report page: pairs that this report would tell only half of. */
export function CombinedWarning({ analysisId, joined }: { analysisId: string; joined: string[] }) {
  const { t } = useLanguage();
  const { data } = useCombined(analysisId, joined.join());
  const half = (data?.items ?? []).filter(p => p.relation !== "IN_CIS" && [p.small_variant, p.copy_number].some(s => s.disposition === "REPORT")
    && !(joined.includes(data?.other_analysis_id ?? "") && [p.small_variant, p.copy_number].every(s => s.disposition === "REPORT")));
  if (!half.length) return null;
  return <div className="combined-warning" role="alert"><strong>{t("combined.half")}</strong><PairTable items={half} /></div>;
}

type Inside = { total: number; heterozygous: number; first_only: boolean; speaks_against: boolean };

/** Whether the small variants inside a loss fit it. */
export function SmallVariantsInside({ analysisId, variantId }: { analysisId: string; variantId: string }) {
  const { t } = useLanguage();
  const [data, setData] = useState<Inside | null>(null);
  useEffect(() => {
    let live = true;
    setData(null);
    apiJson<{ result: Inside | null }>(`/analyses/${analysisId}/variants/${variantId}/cnv/small-variants`).then(d => { if (live) setData(d.result); }).catch(() => undefined);
    return () => { live = false; };
  }, [analysisId, variantId]);
  if (!data) return null;
  const text = data.total ? t("combined.inside").replace("{h}", String(data.heterozygous)).replace("{n}", String(data.total)) : t("combined.insideNone");
  return <p className={data.speaks_against ? "notice error-notice" : "muted"} role={data.speaks_against ? "alert" : undefined}>{text} {data.speaks_against && t("combined.insideAgainst")}</p>;
}
