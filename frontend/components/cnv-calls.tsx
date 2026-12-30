"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { cnvSize } from "./cnv-review";

type Item = { variant_id: string; kind: "LOSS" | "GAIN"; chromosome: string; start: number; end: number; length: number; copy_number: number | null; gene: string | null; gene_count: number; population_frequency: number | null; decision: string };
type Calls = { total: number; candidates: number; left_out: Record<string, number>; items: Item[] };
const PAGE = 200;

/** Every copy-number call of the analysis, also the ones nobody has to decide on, with the reason. */
export function CnvCalls({ analysisId, refreshKey, selectedId, onSelect }: { analysisId: string; refreshKey: string; selectedId?: string; onSelect: (id: string) => void }) {
  const { t, label } = useLanguage();
  const [data, setData] = useState<Calls | null>(null);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => { setOffset(0); }, [analysisId]);
  useEffect(() => {
    if (!refreshKey) { setData(null); return; }
    let live = true;
    apiJson<Calls>(`/analyses/${analysisId}/cnv?limit=${PAGE}&offset=${offset}`).then(d => { if (live) { setData(d); setError(""); } }).catch(e => { if (live) setError((e as Error).message); });
    return () => { live = false; };
  }, [analysisId, refreshKey, offset]);
  return <section className="panel"><div className="panel-head"><div><div className="section-kicker">{t("cnv.calls")}</div>{data && <h3>{data.total} · {t("cnv.toDecide")}: {data.candidates}</h3>}</div></div>
    {error && <div className="notice error-notice" role="alert">{error}</div>}
    {data && <div className="table-scroll"><table className="sl-table"><thead><tr><th>{t("cnv.place")}</th><th>{t("cnv.change")}</th><th>{t("review.gene")}</th><th>{t("cnv.population")}</th><th>{t("cnv.decision")}</th></tr></thead>
      <tbody>{data.items.map(i => <tr key={i.variant_id} aria-selected={i.variant_id === selectedId}>
        <td><button type="button" className="secondary small" onClick={() => onSelect(i.variant_id)}><bdi dir="ltr">{i.chromosome}:{i.start.toLocaleString("en")}-{i.end.toLocaleString("en")}</bdi></button> <small dir="ltr">{cnvSize(i.length)}</small></td>
        <td>{t(i.kind === "LOSS" ? "cnv.loss" : "cnv.gain")}{i.copy_number != null ? ` (${i.copy_number})` : ""}</td><td><bdi dir="ltr">{i.gene ?? "—"}</bdi></td>
        <td>{i.population_frequency == null ? "—" : <bdi dir="ltr">{(i.population_frequency * 100).toFixed(3)} %</bdi>}</td><td>{t(`cnv.decision.${i.decision}` as never)}</td></tr>)}</tbody></table></div>}
    {data && data.total > PAGE && <div className="actions-row"><button type="button" className="secondary" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - PAGE))}>‹</button>
      <span>{offset + 1}–{Math.min(offset + PAGE, data.total)}</span><button type="button" className="secondary" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>›</button></div>}
    {data && Object.keys(data.left_out).length > 0 && <details><summary>{t("cnv.leftOut")}</summary><ul>{Object.entries(data.left_out).map(([k, n]) => <li key={k}>{label(k)}: {n}</li>)}</ul></details>}
  </section>;
}
