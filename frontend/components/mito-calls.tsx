"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { levelText } from "./mito-review";

type Item = { variant_id: string; hgvs_g: string; hgvs_p: string | null; gene: string | null; effect: string; level: number | null; depth: number | null; known_disease: boolean; decision: string; population_frequency: number | null };
type Calls = { total: number; candidates: number; left_out: Record<string, number>; minimum_level: number | null; items: Item[] };

/** Every mitochondrial call of the analysis, also the ones nobody has to decide on, with the reason. */
export function MitoCalls({ analysisId, refreshKey, selectedId, onSelect }: { analysisId: string; refreshKey: string; selectedId?: string; onSelect: (id: string) => void }) {
  const { t, label } = useLanguage();
  const [data, setData] = useState<Calls | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!refreshKey) { setData(null); return; }
    let live = true;
    apiJson<Calls>(`/analyses/${analysisId}/mito`).then(d => { if (live) { setData(d); setError(""); } }).catch(e => { if (live) setError((e as Error).message); });
    return () => { live = false; };
  }, [analysisId, refreshKey]);
  const shown = data ? [...data.items].sort((a, b) => Number(b.decision === "CANDIDATE") - Number(a.decision === "CANDIDATE")) : [];
  return <section className="panel"><div className="panel-head"><div><div className="section-kicker">{t("mito.calls")}</div>{data && <h3>{data.total} · {t("cnv.toDecide")}: {data.candidates}</h3>}</div></div>
    {error && <div className="notice error-notice" role="alert">{error}</div>}
    {data && <div className="table-scroll"><table className="sl-table"><thead><tr><th>{t("reports.variant")}</th><th>{t("review.gene")}</th><th>{t("mito.effect")}</th><th>{t("mito.level")}</th><th>{t("cnv.population")}</th><th>{t("cnv.decision")}</th></tr></thead>
      <tbody>{shown.map(i => <tr key={i.variant_id} aria-selected={i.variant_id === selectedId}>
        <td><button type="button" className="secondary small" onClick={() => onSelect(i.variant_id)}><bdi dir="ltr">{i.hgvs_g.split(":").pop()}</bdi></button>{i.known_disease && <> <span className="badge warning">ClinVar</span></>}</td>
        <td><bdi dir="ltr">{i.gene ?? "—"}</bdi></td><td>{label(i.effect)}{i.hgvs_p && <> <bdi dir="ltr">{i.hgvs_p}</bdi></>}</td><td><bdi dir="ltr">{levelText(i.level)}</bdi></td>
        <td>{i.population_frequency == null ? "—" : <bdi dir="ltr">{(i.population_frequency * 100).toFixed(3)} %</bdi>}</td><td>{t(`mito.decision.${i.decision}` as never)}</td></tr>)}</tbody></table></div>}
    {data?.minimum_level != null && <p className="muted">{t("mito.limit")} <bdi dir="ltr">{levelText(data.minimum_level)}</bdi></p>}
    {data && Object.keys(data.left_out).length > 0 && <details><summary>{t("cnv.leftOut")}</summary><ul>{Object.entries(data.left_out).map(([k, n]) => <li key={k}>{label(k)}: {n}</li>)}</ul></details>}
  </section>;
}
