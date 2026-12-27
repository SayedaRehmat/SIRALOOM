"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

export type Rearrangement = { name: string; kind: string; genotype: string; both_junctions: boolean; genes: Array<{ gene: string; transcript: string; place: string; share: number; score: number | null }>;
  reason: string; text: string[]; population: { identifier: string; frequency: number } | null };
type Results = { total: number; results: Rearrangement[]; counts: Record<string, number>; left_out: Record<string, number>; population_searched: boolean; mobile_elements: number | null };

const geneNames = (r: Rearrangement) => r.genes.map(g => g.gene).join(", ") || "—";

/** What the analysis found; calls that break no gene are only counted. */
export function RearrangementResults({ analysisId, refreshKey }: { analysisId: string; refreshKey: string }) {
  const { t, say, label } = useLanguage();
  const [data, setData] = useState<Results | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!refreshKey) { setData(null); return; }
    let live = true;
    apiJson<Results>(`/analyses/${analysisId}/rearrangements`).then(d => { if (live) { setData(d); setError(""); } }).catch(e => { if (live) setError((e as Error).message); });
    return () => { live = false; };
  }, [analysisId, refreshKey]);
  const table = (rows: Rearrangement[]) => <div className="table-scroll"><table className="sl-table cnv-table"><thead><tr><th>{t("review.gene")}</th><th>{t("rearrangements.change")}</th><th>{t("genes.meaning")}</th></tr></thead>
    <tbody>{rows.map((r, i) => <tr key={`${r.name}:${i}`}><td><strong><bdi dir="ltr">{geneNames(r)}</bdi></strong></td><td>{say(r.name)}<p><bdi dir="ltr">{r.genotype}</bdi></p></td>
      <td>{r.text.length ? r.text.map(x => <p key={x}>{say(x)}</p>) : <span className="badge neutral">{label(r.reason)}</span>}</td></tr>)}</tbody></table></div>;
  const decide = data?.results.filter(r => r.reason === "CANDIDATE") ?? [], other = data?.results.filter(r => r.reason !== "CANDIDATE") ?? [];
  const counts = Object.entries(data?.counts ?? {}).filter(([k]) => k !== "CANDIDATE");
  return <section className="panel"><div className="panel-head"><div><div className="section-kicker">{t("rearrangements.kind")}</div>{data && <h3>{data.total} · {t("cnv.toDecide")}: {decide.length}</h3>}</div></div>
    {error && <div className="notice error-notice" role="alert">{error}</div>}
    {data && !data.population_searched && <p className="notice">{t("rearrangements.noPopulation")}</p>}
    {data?.mobile_elements === 0 && <p className="muted">{t("rearrangements.noElements")}</p>}
    {decide.length > 0 && table(decide)}
    {other.length > 0 && <details><summary>{t("rearrangements.others")} ({other.length})</summary>{table(other)}</details>}
    {counts.length > 0 && <details><summary>{t("rearrangements.notShown")}</summary><ul>{counts.map(([k, n]) => <li key={k}>{label(k)}: {n}</li>)}</ul></details>}
    {data && Object.keys(data.left_out).length > 0 && <details><summary>{t("cnv.leftOut")}</summary><ul>{Object.entries(data.left_out).map(([k, n]) => <li key={k}>{label(k)}: {n}</li>)}</ul></details>}
  </section>;
}

/** One change on the review page. */
export function RearrangementFacts({ change: r }: { change: Rearrangement }) {
  const { t, say } = useLanguage();
  return <details className="clinical-section" open><summary className="section-kicker">{t("rearrangements.kind")}</summary>
    <p><strong><bdi dir="ltr">{geneNames(r)}</bdi></strong> · {say(r.name)}</p>{r.text.map(x => <p key={x}>{say(x)}</p>)}</details>;
}
