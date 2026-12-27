"use client";

import { useCallback, useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Entry = { code: string; strength: string; reason: string; by: "PERSON" | "PROPOSED"; check: boolean };
type Criterion = { code: string; text: string; strengths: string[]; direction: "PATHOGENIC" | "BENIGN" };
export type MitoDetails = {
  gene: string | null; hgvs_g: string; hgvs_p: string | null; level: number | null; level_from: string | null; state: string; depth: number | null; notes: string[]; known_disease: boolean;
  effects: Array<{ gene: string; kind: string; product: string; term: string; protein: string | null }>; people: number;
  population: { homoplasmic: number; heteroplasmic: number; number: number; highest_level: number; haplogroup_marker: boolean } | null;
  entries: Entry[]; removed: string[]; result: string; conflict: boolean; criteria: Criterion[]; reference: string; review_status: string | null; review_version: number | null;
};
type Row = { code: string; strength: string; reason: string };

export const isMito = (classification: any) => classification?.framework_name === "ACMG/AMP mtDNA";
export const levelText = (level: number | null) => level == null ? "—" : `${Number((level * 100).toFixed(1))} %`;
const path = (analysisId: string, variantId: string) => `/analyses/${analysisId}/variants/${variantId}/mito`;

/** The details of one mitochondrial variant; loaded again when ``version`` changes. */
export function useMito(analysisId: string, variantId: string | undefined, active: boolean, version: unknown) {
  const [data, setData] = useState<MitoDetails | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    if (!active || !analysisId || !variantId) { setData(null); setError(""); return; }
    try { setData(await apiJson<MitoDetails>(path(analysisId, variantId))); setError(""); }
    catch (e) { setData(null); setError((e as Error).message); }
  }, [analysisId, variantId, active]);
  useEffect(() => { void load(); }, [load, version]);
  return { data, error, setData };
}

/** The call, its level and what gnomAD says. */
export function MitoFacts({ data }: { data: MitoDetails }) {
  const { t, say, label } = useLanguage();
  const p = data.population;
  return <details className="clinical-section" open><summary className="section-kicker">{t("mito.facts")}</summary>
    <div className="clinical-card">
      <div className="context-row"><span>HGVS m.</span><strong dir="ltr">{data.hgvs_g}</strong></div>
      {data.effects.map(e => <div className="context-row" key={e.gene}><span><bdi>{e.gene}</bdi> · <bdi>{e.product}</bdi></span><strong>{label(e.term)}{e.protein && <> · <bdi dir="ltr">{e.protein}</bdi></>}</strong></div>)}
      <div className="context-row"><span>{t("mito.level")}</span><strong><bdi dir="ltr">{levelText(data.level)}</bdi> · {label(data.state)}{data.depth != null && <> · {t("mito.depth")} <bdi dir="ltr">{data.depth}</bdi></>}</strong></div>
      <div className="context-row"><span>{t("mito.population")}</span><strong>{t("mito.populationText").replace("{a}", String(p?.homoplasmic ?? 0)).replace("{b}", String(p?.heteroplasmic ?? 0)).replace("{n}", String(p?.number ?? data.people))}</strong></div>
    </div>
    {data.notes.map(n => <p className="notice" key={n}>{say(n)}</p>)}
    <p className="muted">{t("mito.levelHelp")}</p>
  </details>;
}

/** The criteria for mitochondrial DNA. The server derives the class; it is shown here only after saving. */
export function MitoCriteria({ analysisId, variantId, data, canEdit, onSaved }: { analysisId: string; variantId: string; data: MitoDetails; canEdit: boolean; onSaved: (data: MitoDetails) => void }) {
  const { t, say, label } = useLanguage();
  const [rows, setRows] = useState<Row[]>([]);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setRows(data.entries.map(({ code, strength, reason: basis }) => ({ code, strength, reason: basis }))); setReason(""); setMessage(""); }, [data]);
  const criterion = (code: string) => data.criteria.find(c => c.code === code);
  const saved = (code: string) => data.entries.find(e => e.code === code);
  const changed = rows.length !== data.entries.length || rows.some(r => { const e = saved(r.code); return !e || r.strength !== e.strength || r.reason.trim() !== e.reason; });
  const editable = canEdit && data.review_status !== "APPROVED" && data.review_version != null;
  const set = (code: string, change: Partial<Row>) => setRows(v => v.map(r => r.code === code ? { ...r, ...change } : r));
  const add = (code: string) => { const c = criterion(code); if (c) setRows(v => [...v, { code, strength: c.strengths[0], reason: "" }]); };
  const save = async () => {
    setBusy(true); setMessage("");
    try {
      onSaved(await apiJson<MitoDetails>(`${path(analysisId, variantId)}/criteria`, { method: "PUT", body: JSON.stringify({
        expected_version: data.review_version, reason: reason.trim(), entries: rows.map(r => ({ ...r, reason: r.reason.trim() || null })) }) }));
    } catch (e) { setMessage((e as Error).message); }
    finally { setBusy(false); }
  };
  return <details className="clinical-section" open><summary className="section-kicker">{t("mito.criteria")}</summary>
    <div className="points-summary"><div className="points-head"><strong>{t("mito.class")}</strong><span className="badge neutral">{label(data.result)}</span></div>
      {data.conflict && <p className="notice todo">{t("mito.conflict")}</p>}</div>
    <table className="sl-table cnv-table"><thead><tr><th>{t("cnv.criterion")}</th><th>{t("cnv.meaning")}</th><th>{t("mito.strength")}</th><th>{t("cnv.basis")}</th>{editable && <th />}</tr></thead>
      <tbody>{rows.map(r => { const c = criterion(r.code), e = saved(r.code); return <tr key={r.code}>
        <td><strong>{r.code}</strong></td>
        <td>{c && say(c.text)}{e?.by === "PROPOSED" && <> <span className="badge neutral">{t("cnv.proposed")}</span></>}{e?.check && <> <span className="badge warning">{t("cnv.check")}</span></>}</td>
        <td>{editable && c && c.strengths.length > 1 ? <select aria-label={`${r.code} ${t("mito.strength")}`} value={r.strength} onChange={x => set(r.code, { strength: x.target.value })}>{c.strengths.map(s => <option key={s} value={s}>{label(s)}</option>)}</select> : label(r.strength)}</td>
        <td>{editable && (e?.by !== "PROPOSED" || r.strength !== e.strength) ? <textarea rows={2} dir="auto" aria-label={`${r.code} ${t("cnv.basis")}`} value={r.reason} onChange={x => set(r.code, { reason: x.target.value })} placeholder={t("cnv.basisHelp")} /> : say(r.reason)}</td>
        {editable && <td><button type="button" className="secondary small" onClick={() => setRows(v => v.filter(x => x.code !== r.code))}>{t("cnv.remove")}</button></td>}
      </tr>; })}{!rows.length && <tr><td colSpan={5}>{t("mito.none")}</td></tr>}</tbody></table>
    {data.removed.length > 0 && <p className="muted">{t("cnv.removed")} <bdi dir="ltr">{data.removed.join(", ")}</bdi></p>}
    {editable && <div className="m10-form-grid">
      <label>{t("cnv.add")}<select value="" onChange={x => add(x.target.value)}><option value="">—</option>
        {data.criteria.filter(c => !rows.some(r => r.code === c.code)).map(c => <option key={c.code} value={c.code}>{c.code} · {say(c.text)}</option>)}</select></label>
      {changed && <label>{t("mito.why")}<input value={reason} onChange={x => setReason(x.target.value)} maxLength={5000} /></label>}
      {changed && <button type="button" className="primary" disabled={busy || !reason.trim()} onClick={() => void save()}>{t("mito.save")}</button>}
    </div>}
    {message && <div className="notice error-notice" role="alert">{message}</div>}
    <p className="muted">{t("mito.manual")}</p><p className="muted" dir="ltr">{data.reference}</p>
  </details>;
}
