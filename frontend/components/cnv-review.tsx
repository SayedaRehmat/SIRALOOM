"use client";

import { useCallback, useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Entry = { code: string; points: number; reason: string; by: "PERSON" | "PROPOSED"; check: boolean; counted: number };
type Criterion = { code: string; section: number; text: string; suggested: number; low: number; high: number };
type Gene = { gene: string; transcript: string; contained: boolean; exons: string; exon_count: number; haploinsufficiency: number | null; triplosensitivity: number | null };
type Region = { name: string; identifier: string; covered: number; haploinsufficiency: number | null; triplosensitivity: number | null };
export type CnvDetails = {
  kind: "LOSS" | "GAIN"; chromosome: string; start: number; end: number; length: number; copy_number: number | null; gene: string | null; hgvs_g: string | null;
  genes: Gene[]; regions: Region[]; notes: string[]; quality: string | null; start_uncertainty: number[] | null; end_uncertainty: number[] | null;
  population_searched: boolean; population: { identifier: string; frequency: number; count: number | null; number: number | null } | null;
  entries: Entry[]; removed: string[]; total: number; result: string; criteria: Criterion[]; reference: string; review_status: string | null; review_version: number | null;
};
type Row = { code: string; points: string; reason: string };

export const isCnv = (classification: any) => classification?.framework_name === "ACMG/ClinGen CNV";
export const cnvSize = (length: number) => length >= 1e6 ? `${(length / 1e6).toFixed(2)} Mb` : length >= 1e3 ? `${(length / 1e3).toFixed(1)} kb` : `${length} bp`;
const cnvPath = (analysisId: string, variantId: string) => `/analyses/${analysisId}/variants/${variantId}/cnv`;

/** The details of one copy-number variant; loaded again when ``version`` changes. */
export function useCnv(analysisId: string, variantId: string | undefined, active: boolean, version: unknown) {
  const [data, setData] = useState<CnvDetails | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    if (!active || !analysisId || !variantId) { setData(null); return; }
    try { setData(await apiJson<CnvDetails>(cnvPath(analysisId, variantId))); setError(""); }
    catch (e) { setData(null); setError((e as Error).message); }
  }, [analysisId, variantId, active]);
  useEffect(() => { void load(); }, [load, version]);
  return { data, error, setData };
}

/** What the call is and what the installed data say about it. */
export function CnvFacts({ data }: { data: CnvDetails }) {
  const { t, say } = useLanguage();
  const [all, setAll] = useState(false);
  const important = (g: Gene) => g.haploinsufficiency === 3 || g.triplosensitivity === 3;
  const genes = [...data.genes].sort((a, b) => Number(important(b)) - Number(important(a)));
  const score = (n: number | null) => n == null ? "—" : String(n);
  return <details className="clinical-section" open><summary className="section-kicker">{t("cnv.facts")}</summary>
    <div className="clinical-card">
      <div className="context-row"><span>{t("cnv.change")}</span><strong>{t(data.kind === "LOSS" ? "cnv.loss" : "cnv.gain")}{data.copy_number != null ? ` · ${t("cnv.copies")} ${data.copy_number}` : ""}</strong></div>
      <div className="context-row"><span>{t("cnv.place")}</span><strong dir="ltr">{data.chromosome}:{data.start.toLocaleString("en")}-{data.end.toLocaleString("en")} · {cnvSize(data.length)}</strong></div>
      {data.hgvs_g && <div className="context-row"><span>HGVS g.</span><strong dir="ltr">{data.hgvs_g}</strong></div>}
      {(data.start_uncertainty || data.end_uncertainty) && <div className="context-row"><span>{t("cnv.uncertain")}</span><strong dir="ltr">{data.start_uncertainty?.join("…") ?? "—"} / {data.end_uncertainty?.join("…") ?? "—"}</strong></div>}
      <div className="context-row"><span>{t("cnv.population")}</span><strong>{!data.population_searched ? t("cnv.populationMissing") : !data.population ? t("cnv.populationNone")
        : <bdi dir="ltr">{(data.population.frequency * 100).toFixed(3)} % · {data.population.identifier}</bdi>}</strong></div>
    </div>
    {data.notes.map(n => <p className="notice" key={n}>{say(n)}</p>)}
    {data.regions.length > 0 && <><h4>{t("cnv.regions")}</h4><table className="sl-table cnv-table"><thead><tr><th>{t("cnv.region")}</th><th>{t("cnv.covered")}</th><th>{t("cnv.hi")}</th><th>{t("cnv.ts")}</th></tr></thead>
      <tbody>{data.regions.map(r => <tr key={r.identifier}><td><bdi>{r.name}</bdi> <small>{r.identifier}</small></td><td>{Math.round(r.covered * 100)} %</td><td>{score(r.haploinsufficiency)}</td><td>{score(r.triplosensitivity)}</td></tr>)}</tbody></table></>}
    <h4>{t("cnv.genes")} ({data.genes.length})</h4>
    {genes.length > 0 && <table className="sl-table cnv-table"><thead><tr><th>{t("review.gene")}</th><th>{t("cnv.part")}</th><th>{t("cnv.hi")}</th><th>{t("cnv.ts")}</th></tr></thead>
      <tbody>{(all ? genes : genes.slice(0, 12)).map(g => <tr key={g.gene}><td><strong>{g.gene}</strong> <small dir="ltr">{g.transcript}</small></td>
        <td>{g.contained ? t("cnv.whole") : g.exons ? `${t("cnv.exon")} ${g.exons} / ${g.exon_count}` : t("cnv.intron")}</td><td>{score(g.haploinsufficiency)}</td><td>{score(g.triplosensitivity)}</td></tr>)}</tbody></table>}
    {genes.length > 12 && <button type="button" className="secondary small" onClick={() => setAll(!all)}>{t(all ? "cnv.fewer" : "cnv.all")}</button>}
    <p className="muted">{t("cnv.scoreHelp")}</p>
  </details>;
}

/** The points of ACMG/ClinGen 2020. The server derives the class; it is shown here only after saving. */
export function CnvPoints({ analysisId, variantId, data, canEdit, onSaved }: { analysisId: string; variantId: string; data: CnvDetails; canEdit: boolean; onSaved: (data: CnvDetails) => void }) {
  const { t, say, label } = useLanguage();
  const [rows, setRows] = useState<Row[]>([]);
  const [reason, setReason] = useState("");
  const [adding, setAdding] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setRows(data.entries.map(e => ({ code: e.code, points: e.points.toFixed(2), reason: e.reason }))); setReason(""); setAdding(""); setMessage(""); }, [data]);
  const criterion = (code: string) => data.criteria.find(c => c.code === code)!;
  const saved = (code: string) => data.entries.find(e => e.code === code);
  const changed = rows.length !== data.entries.length || rows.some(r => { const e = saved(r.code); return !e || Number(r.points) !== e.points || r.reason.trim() !== e.reason; });
  const editable = canEdit && data.review_status !== "APPROVED" && data.review_version != null;
  const set = (code: string, change: Partial<Row>) => setRows(v => v.map(r => r.code === code ? { ...r, ...change } : r));
  const add = (code: string) => { if (!code) return; setRows(v => [...v, { code, points: criterion(code).suggested.toFixed(2), reason: "" }].sort((a, b) => a.code.localeCompare(b.code))); setAdding(""); };
  const save = async () => {
    setBusy(true); setMessage("");
    try {
      onSaved(await apiJson<CnvDetails>(`${cnvPath(analysisId, variantId)}/points`, { method: "PUT", body: JSON.stringify({
        expected_version: data.review_version, reason: reason.trim(), entries: rows.map(r => ({ code: r.code, points: Number(r.points), reason: r.reason.trim() || null })) }) }));
    } catch (e) { setMessage((e as Error).message); }
    finally { setBusy(false); }
  };
  return <details className="clinical-section" open><summary className="section-kicker">{t("cnv.points")}</summary>
    <div className="points-summary"><div className="points-head"><strong>{t("cnv.total")}: <bdi dir="ltr">{data.total.toFixed(2)}</bdi></strong><span className="badge neutral">{label(data.result)}</span></div>
      <p className="muted">{t("cnv.limits")}</p></div>
    <table className="sl-table cnv-table"><thead><tr><th>{t("cnv.criterion")}</th><th>{t("cnv.meaning")}</th><th>{t("cnv.value")}</th><th>{t("cnv.basis")}</th>{editable && <th />}</tr></thead>
      <tbody>{rows.map(r => { const c = criterion(r.code), e = saved(r.code), fixed = c.low === c.high; return <tr key={r.code}>
        <td><strong>{r.code}</strong></td>
        <td>{say(c.text)}{e?.by === "PROPOSED" && <> <span className="badge neutral">{t("cnv.proposed")}</span></>}{e?.check && <> <span className="badge warning">{t("cnv.check")}</span></>}</td>
        <td>{editable && !fixed ? <><input type="number" dir="ltr" aria-label={`${r.code} ${t("cnv.value")}`} step="0.01" min={c.low} max={c.high} value={r.points} onChange={x => set(r.code, { points: x.target.value })} />
          <small dir="ltr">{c.low.toFixed(2)} … {c.high.toFixed(2)}</small></> : <bdi dir="ltr">{r.points}</bdi>}{e && e.counted !== e.points && <small>{t("cnv.counts")} <bdi dir="ltr">{e.counted.toFixed(2)}</bdi></small>}</td>
        <td>{editable && (e?.by !== "PROPOSED" || Number(r.points) !== e.points) ? <textarea rows={2} dir="auto" aria-label={`${r.code} ${t("cnv.basis")}`} value={r.reason} onChange={x => set(r.code, { reason: x.target.value })} placeholder={t("cnv.basisHelp")} /> : say(r.reason)}</td>
        {editable && <td><button type="button" className="secondary small" onClick={() => setRows(v => v.filter(x => x.code !== r.code))}>{t("cnv.remove")}</button></td>}
      </tr>; })}</tbody></table>
    {data.removed.length > 0 && <p className="muted">{t("cnv.removed")} <bdi dir="ltr">{data.removed.join(", ")}</bdi></p>}
    {editable && <div className="m10-form-grid">
      <label>{t("cnv.add")}<select value={adding} onChange={x => add(x.target.value)}><option value="">—</option>
        {data.criteria.filter(c => !rows.some(r => r.code === c.code)).map(c => <option key={c.code} value={c.code}>{c.code} · {say(c.text)}</option>)}</select></label>
      {changed && <label>{t("cnv.why")}<input value={reason} onChange={x => setReason(x.target.value)} maxLength={5000} /></label>}
      {changed && <button type="button" className="primary" disabled={busy || !reason.trim() || rows.some(r => r.points.trim() === "" || !Number.isFinite(Number(r.points)))} onClick={() => void save()}>{t("cnv.save")}</button>}
    </div>}
    {message && <div className="notice error-notice" role="alert">{message}</div>}
    <p className="muted">{t("cnv.manual")}</p><p className="muted" dir="ltr">{data.reference}</p>
  </details>;
}
