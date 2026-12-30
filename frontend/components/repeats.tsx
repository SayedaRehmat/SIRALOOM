"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

export type RepeatLocus = { locus: string; gene: string; disease: string; inheritance: string; motif: string; result: string; category: string; text: string[]; normal_to: number | null; disease_from: number; adult: boolean };
type Results = { catalog: string | null; results: RepeatLocus[]; not_in_the_file: string[]; left_out: Record<string, number> };

const DECIDE = ["EXPANDED", "PREMUTATION", "REDUCED", "CARRIER", "SIZE_UNCERTAIN"];
const rank = (r: RepeatLocus) => { const i = [...DECIDE, "MOTIF_UNKNOWN", "NO_RESULT", "INTERMEDIATE", "NORMAL"].indexOf(r.category); return i < 0 ? 99 : i; };

function Category({ category }: { category: string }) {
  const { t } = useLanguage();
  return <span className={`badge ${category === "NORMAL" ? "success" : DECIDE.includes(category) ? "warning" : "neutral"}`}>{t(`repeats.category.${category}` as never)}</span>;
}

/** Every locus of the analysis. Normal ones are folded away. */
export function RepeatResults({ analysisId, refreshKey }: { analysisId: string; refreshKey: string }) {
  const { t, say, label } = useLanguage();
  const [data, setData] = useState<Results | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!refreshKey) { setData(null); return; }
    let live = true;
    apiJson<Results>(`/analyses/${analysisId}/repeats`).then(d => { if (live) { setData(d); setError(""); } }).catch(e => { if (live) setError((e as Error).message); });
    return () => { live = false; };
  }, [analysisId, refreshKey]);
  const table = (rows: RepeatLocus[]) => <div className="table-scroll"><table className="sl-table cnv-table"><thead><tr><th>{t("review.gene")}</th><th>{t("repeats.count")}</th><th>{t("repeats.ranges")}</th><th>{t("genes.meaning")}</th></tr></thead>
    <tbody>{rows.map(r => <tr key={r.locus}><td><strong><bdi dir="ltr">{r.gene}</bdi></strong><p><bdi dir="ltr">{r.disease}</bdi></p></td><td><bdi dir="ltr">({r.motif})</bdi> <strong>{r.result === "no result" ? say(r.result) : <bdi dir="ltr">{r.result}</bdi>}</strong></td>
      <td>{r.normal_to != null && <>{t("repeats.normalTo")} {r.normal_to}<br /></>}{t("repeats.diseaseFrom")} {r.disease_from}</td><td><Category category={r.category} />{r.category !== "NORMAL" && r.text.map(x => <p key={x}>{say(x)}</p>)}</td></tr>)}</tbody></table></div>;
  const sorted = data ? [...data.results].sort((a, b) => rank(a) - rank(b)) : [];
  const normal = sorted.filter(r => r.category === "NORMAL"), other = sorted.filter(r => r.category !== "NORMAL");
  return <section className="panel"><div className="panel-head"><div><div className="section-kicker">{t("repeats.kind")}</div>{data && <h3>{sorted.length} · {t("cnv.toDecide")}: {other.filter(r => DECIDE.includes(r.category)).length}</h3>}</div></div>
    {error && <div className="notice error-notice" role="alert">{error}</div>}
    {other.length > 0 && table(other)}
    {normal.length > 0 && <details open={!other.length}><summary>{t("repeats.category.NORMAL")} ({normal.length})</summary>{table(normal)}</details>}
    {data && data.not_in_the_file.length > 0 && <p className="muted">{t("repeats.missing")}: <bdi dir="ltr">{data.not_in_the_file.join(", ")}</bdi></p>}
    {data && Object.keys(data.left_out).length > 0 && <details><summary>{t("cnv.leftOut")}</summary><ul>{Object.entries(data.left_out).map(([k, n]) => <li key={k}>{label(k)}: {n}</li>)}</ul></details>}
    {data && <p className="muted" dir="ltr">STRchive {data.catalog} (CC BY 4.0), https://strchive.org</p>}
  </section>;
}

/** One locus on the review page. */
export function RepeatFacts({ locus: r }: { locus: RepeatLocus }) {
  const { t, say } = useLanguage();
  return <details className="clinical-section" open><summary className="section-kicker">{t("repeats.kind")}</summary>
    <p><strong><bdi dir="ltr">{r.gene} ({r.motif}) {r.result}</bdi></strong> <Category category={r.category} /></p>
    <p><bdi dir="ltr">{r.disease}</bdi>{r.inheritance && <> · <bdi dir="ltr">{r.inheritance}</bdi></>}</p>
    <p className="muted">{r.normal_to != null && <>{t("repeats.normalTo")} {r.normal_to} · </>}{t("repeats.diseaseFrom")} {r.disease_from}</p>
    {r.text.map(x => <p key={x}>{say(x)}</p>)}</details>;
}
