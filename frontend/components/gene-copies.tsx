"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "../lib/api-base";
import { apiJson } from "../lib/api-client";
import { getAccessToken } from "../lib/auth-client";
import { useLanguage } from "../lib/i18n";
import { refusalText } from "../lib/server-text";
import { RearrangementFacts, type Rearrangement } from "./rearrangements";
import { RepeatFacts, type RepeatLocus } from "./repeats";

export type GeneStatement = { gene: string; result: string; category: string; text: string[]; source: string };
type Result = { source: string | null; statements: GeneStatement[] };
type Details = Result & { result?: RepeatLocus | null; rearrangement?: Rearrangement | null; name: string; reference: string; entry: { class: string; reason: string; by: "PERSON" | "PROPOSED" } | null; classes: string[]; review_status: string | null; review_version: number | null };

/** Kinds of analysis whose class is chosen as a whole, by the last part of their address. */
export type KnownKind = "gene-copies" | "repeats" | "rearrangements" | "chromosomes";
export const knownKind = (classification: any): KnownKind | null => classification?.framework_name === "Known allele" ? "gene-copies" : classification?.framework_name === "Repeat length" ? "repeats" : classification?.framework_name === "Broken gene" ? "rearrangements" : classification?.framework_name === "Chromosome number" ? "chromosomes" : null;
const path = (analysisId: string, variantId: string, kind: KnownKind) => `/analyses/${analysisId}/variants/${variantId}/${kind}`;

/** What was measured and what it means, one row for each gene. */
export function GeneStatements({ data, chromosomes = false }: { data: Result; chromosomes?: boolean }) {
  const { t, say } = useLanguage();
  return <><p className="muted">{t("genes.method")}: <bdi>{data.source ?? "—"}</bdi></p>
    <table className="sl-table cnv-table"><thead><tr><th>{t(chromosomes ? "chromosomes.chromosome" : "review.gene")}</th><th>{t("genes.result")}</th><th>{t("genes.meaning")}</th></tr></thead>
      <tbody>{data.statements.map(s => <tr key={s.gene}><td><strong>{chromosomes ? say(s.gene) : <bdi>{s.gene}</bdi>}</strong></td><td>{say(s.result)}</td>
        <td><span className={`badge ${["NORMAL", "NOT_CARRIER"].includes(s.category) ? "success" : s.category === "NOT_READ" ? "neutral" : "warning"}`}>{t(`genes.category.${s.category}` as never)}</span>{s.text.map(x => <p key={x}>{say(x)}</p>)}</td></tr>)}</tbody></table>
    {[...new Set(data.statements.map(s => s.source).filter(Boolean))].map(s => <p className="muted" dir="ltr" key={s}>{s}</p>)}</>;
}

/** The result of the whole analysis, on the Variants page. */
export function GeneCopyResult({ analysisId, refreshKey, kind = "gene-copies" }: { analysisId: string; refreshKey: string; kind?: "gene-copies" | "chromosomes" }) {
  const { t } = useLanguage();
  const [data, setData] = useState<Result | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!refreshKey) { setData(null); return; }
    let live = true;
    apiJson<Result>(`/analyses/${analysisId}/${kind}`).then(d => { if (live) { setData(d); setError(""); } }).catch(e => { if (live) setError((e as Error).message); });
    return () => { live = false; };
  }, [analysisId, refreshKey, kind]);
  return <section className="panel"><div className="panel-head"><div className="section-kicker">{t(kind === "chromosomes" ? "chromosomes.title" : "genes.title")}</div></div>
    {error && <div className="notice error-notice" role="alert">{error}</div>}{data && <GeneStatements data={data} chromosomes={kind === "chromosomes"} />}</section>;
}

/** The result and the class of one changed chromosome. */
export function useKnownChange(analysisId: string, variantId: string | undefined, kind: KnownKind | null, version: unknown) {
  const [data, setData] = useState<Details | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!kind || !analysisId || !variantId) { setData(null); setError(""); return; }
    let live = true;
    apiJson<Details>(path(analysisId, variantId, kind)).then(d => { if (live) { setData(d); setError(""); } }).catch(e => { if (live) { setData(null); setError((e as Error).message); } });
    return () => { live = false; };
  }, [analysisId, variantId, kind, version]);
  return { data, error, setData };
}

export function KnownChangeFacts({ data, kind }: { data: Details; kind?: KnownKind | null }) {
  const { t, say } = useLanguage();
  if (data.rearrangement) return <RearrangementFacts change={data.rearrangement} />;
  if (data.result) return <RepeatFacts locus={data.result} />;
  return <details className="clinical-section" open><summary className="section-kicker">{t(kind === "chromosomes" ? "chromosomes.title" : "genes.title")}</summary><p><strong>{say(data.name)}</strong></p><GeneStatements data={data} chromosomes={kind === "chromosomes"} /></details>;
}

export function KnownChangeClass({ analysisId, variantId, kind, data, canEdit, onSaved }: { analysisId: string; variantId: string; kind: KnownKind; data: Details; canEdit: boolean; onSaved: (d: Details) => void }) {
  const { t, say, label } = useLanguage();
  const [chosen, setChosen] = useState("");
  const [basis, setBasis] = useState("");
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setChosen(data.entry?.class ?? ""); setBasis(data.entry?.by === "PERSON" ? data.entry.reason : ""); setReason(""); setMessage(""); }, [data]);
  const editable = canEdit && data.review_status !== "APPROVED" && data.review_version != null;
  const changed = chosen !== data.entry?.class || (data.entry?.by === "PERSON" && basis.trim() !== data.entry.reason);
  const save = async () => {
    setBusy(true); setMessage("");
    try { onSaved(await apiJson<Details>(`${path(analysisId, variantId, kind)}/class`, { method: "PUT", body: JSON.stringify({ expected_version: data.review_version, chosen, basis: basis.trim(), reason: reason.trim() }) })); }
    catch (e) { setMessage((e as Error).message); }
    finally { setBusy(false); }
  };
  return <details className="clinical-section" open><summary className="section-kicker">{t("genes.class")}</summary>
    <div className="points-summary"><div className="points-head"><strong>{say(data.name)}</strong><span className="badge neutral">{label(data.entry?.class ?? "")}</span></div>
      <p className="muted">{data.entry?.by === "PROPOSED" && <>{t("cnv.proposed")}: </>}{say(data.entry?.reason ?? "")}</p></div>
    {editable && <div className="m10-form-grid">
      <label>{t("genes.class")}<select value={chosen} onChange={e => setChosen(e.target.value)}>{data.classes.map(c => <option key={c} value={c}>{label(c)}</option>)}</select></label>
      {changed && <><label>{t("cnv.basis")}<input value={basis} onChange={e => setBasis(e.target.value)} maxLength={5000} placeholder={t("cnv.basisHelp")} /></label>
        <label>{t("genes.why")}<input value={reason} onChange={e => setReason(e.target.value)} maxLength={5000} /></label>
        <button type="button" className="primary" disabled={busy || !reason.trim() || !basis.trim()} onClick={() => void save()}>{t("genes.save")}</button></>}
    </div>}
    {message && <div className="notice error-notice" role="alert">{message}</div>}
    <p className="muted">{t(kind === "rearrangements" ? "rearrangements.classHelp" : kind === "chromosomes" ? "chromosomes.classHelp" : "genes.classHelp")}</p><p className="muted" dir="ltr">{data.reference}</p>
  </details>;
}

type Offer = { turned_on: boolean; licensed: boolean; alleles: string[]; variants: Array<{ name: string; label: string }>; genes: string[]; known: Record<string, string[]> };
type Pair = { side1: string; side2: string; phased: boolean; copies: string };
const PAIRS = ["CYP21A2", "GBA1", "PMS2"] as const;
const EMPTY: Pair = { side1: "", side2: "", phased: false, copies: "" };

/** Add a result (a caller's file, or typed in) and start its analysis. */
export function AddGeneResult({ caseId, specimenId, assayId, disabled, onStarted }: { caseId: string; specimenId: string; assayId: string; disabled: boolean; onStarted: (analysisId: string) => void }) {
  const { t, say } = useLanguage();
  const [offer, setOffer] = useState<Offer | null>(null);
  const [genes, setGenes] = useState<string[]>([]);
  const [pairs, setPairs] = useState<Record<string, Pair>>({});
  const [way, setWay] = useState<"file" | "form">("file");
  const [file, setFile] = useState<File | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [askSample, setAskSample] = useState(false);
  const [method, setMethod] = useState("");
  const [smn, setSmn] = useState({ smn1: "", smn2: "", marker: "", modifier: "" });
  const [first, setFirst] = useState(""); const [second, setSecond] = useState("");
  const [variants, setVariants] = useState<Array<{ name: string; copies: string }>>([]);
  const [examined, setExamined] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => { apiJson<Offer>("/gene-copies/availability").then(setOffer).catch(() => setOffer(null)); }, []);
  if (!offer?.turned_on || !offer.licensed) return null;
  const number = (v: string) => v === "" ? null : Number(v);
  const chosen = (g: string) => genes.includes(g);
  const hasSmn = chosen("SMN1") && (smn.smn1 !== "" || smn.smn2 !== ""), hasHba = chosen("HBA") && Boolean(first && second);
  const complete = genes.length > 0 && (!chosen("SMN1") || hasSmn) && (!chosen("HBA") || hasHba) && (!chosen("PMS2") || Boolean(pairs.PMS2?.copies || pairs.PMS2?.side1 || pairs.PMS2?.side2));
  const changes = (text: string) => text.split(/[,;]/).map(x => x.trim()).filter(Boolean);
  const pair = (g: string) => {
    if (!chosen(g)) return null;
    const p = pairs[g] ?? EMPTY, sides = [changes(p.side1), changes(p.side2)];
    return { alleles: g === "PMS2" && !sides[0].length && !sides[1].length ? null : sides, phased: p.phased, copies: number(p.copies) };
  };
  const ready = way === "file" ? Boolean(file) && genes.length > 0 && (!askSample || confirmed) : method.trim().length >= 3 && complete && variants.every(v => v.name.trim());
  const add = async () => {
    setBusy(true); setMessage("");
    try {
      let added: { artifact_id: string };
      if (way === "file") {
        const form = new FormData(); form.append("file", file!); form.append("specimen_id", specimenId); form.append("sample_confirmed", String(confirmed)); form.append("genes", genes.join(","));
        const token = await getAccessToken();
        const response = await fetch(`${API_BASE}/cases/${caseId}/gene-copies/file`, { method: "POST", body: form, headers: token ? { Authorization: `Bearer ${token}` } : {} });
        const body = await response.json().catch(() => null);
        if (body?.detail?.code === "SAMPLE_NOT_NAMED") setAskSample(true);
        if (!response.ok) throw new Error(refusalText(body, response.status));
        added = body;
      } else added = await apiJson(`/cases/${caseId}/gene-copies/entered`, { method: "POST", body: JSON.stringify({
        specimen_id: specimenId, method: method.trim(),
        smn: hasSmn ? { smn1: number(smn.smn1), smn2: number(smn.smn2), marker: smn.marker === "" ? null : smn.marker === "yes", modifier: number(smn.modifier) } : null,
        hba: hasHba ? { alleles: [first, second], variants: variants.map(v => ({ name: v.name.trim(), copies: Number(v.copies) })), variants_examined: examined } : null,
        cyp21a2: pair("CYP21A2"), gba1: pair("GBA1"), pms2: pair("PMS2") }) });
      const made = await apiJson<{ analysis_id: string }>(`/cases/${caseId}/analyses`, { method: "POST", body: JSON.stringify({
        input_artifact_id: added.artifact_id, assay_id: assayId || null, analysis_type: "VARIANT_INTERPRETATION", workflow_id: "gene-copies-v1", workflow_version: "1", reference_build: "GRCh38" }) });
      await apiJson(`/analyses/${made.analysis_id}/start`, { method: "POST" });
      onStarted(made.analysis_id);
    } catch (e) { setMessage((e as Error).message); }
    finally { setBusy(false); }
  };
  const count = (key: keyof typeof smn, text: string) => <label>{text}<select value={smn[key]} onChange={e => setSmn(v => ({ ...v, [key]: e.target.value }))}><option value="">{t("genes.unknown")}</option>{[0, 1, 2, 3, 4, 5, 6].map(n => <option key={n} value={n}>{n}</option>)}</select></label>;
  const chromosome = (value: string, set: (v: string) => void, text: string) => <label>{text}<select dir="ltr" value={value} onChange={e => set(e.target.value)}><option value="">—</option>{offer.alleles.map(a => <option key={a} value={a}>{a.replace(/a/g, "α")}</option>)}</select></label>;
  return <details className="gene-result"><summary>{t("genes.add")}</summary>
    <p className="muted">{t("genes.addHelp")}</p>
    <fieldset className="gene-choice"><legend>{t("genes.ordered")}</legend>{offer.genes.map(g => <label className="inline" key={g}><input type="checkbox" checked={chosen(g)} onChange={e => setGenes(x => e.target.checked ? [...x, g] : x.filter(y => y !== g))} />{t(`genes.name.${g}` as never)}</label>)}</fieldset>
    <div className="m10-form-grid">
      <label>{t("genes.way")}<select value={way} onChange={e => { setWay(e.target.value as "file" | "form"); setMessage(""); }}><option value="file">{t("genes.wayFile")}</option><option value="form">{t("genes.wayForm")}</option></select></label>
      {way === "file" ? <label>{t("genes.file")}<input type="file" accept=".json,.tsv" onChange={e => { setFile(e.target.files?.[0] ?? null); setAskSample(false); setConfirmed(false); setMessage(""); }} /></label>
        : <label>{t("genes.method")}<input value={method} onChange={e => setMethod(e.target.value)} maxLength={200} placeholder="MLPA P460" /></label>}
      {way === "form" && chosen("SMN1") && <>{count("smn1", t("genes.smn1"))}{count("smn2", t("genes.smn2"))}
        <label>{t("genes.marker")}<select value={smn.marker} onChange={e => setSmn(v => ({ ...v, marker: e.target.value }))}><option value="">{t("genes.notExamined")}</option><option value="no">{t("genes.notFound")}</option><option value="yes">{t("genes.found")}</option></select></label>
        {smn.smn1 === "0" && count("modifier", t("genes.modifier"))}</>}
      {way === "form" && chosen("HBA") && <>{chromosome(first, setFirst, t("genes.first"))}{chromosome(second, setSecond, t("genes.second"))}
        {hasHba && <label className="inline"><input type="checkbox" checked={examined} onChange={e => setExamined(e.target.checked)} />{t("genes.examined")}</label>}</>}
    </div>
    {way === "form" && PAIRS.filter(chosen).map(g => { const p = pairs[g] ?? EMPTY, set = (v: Partial<Pair>) => setPairs(x => ({ ...x, [g]: { ...(x[g] ?? EMPTY), ...v } }));
      return <fieldset key={g}><legend>{t(`genes.name.${g}` as never)}</legend><div className="m10-form-grid">
        <label>{t("genes.side1")}<input dir="ltr" list={`known-${g}`} value={p.side1} onChange={e => set({ side1: e.target.value })} maxLength={500} /></label>
        <label>{t("genes.side2")}<input dir="ltr" list={`known-${g}`} value={p.side2} onChange={e => set({ side2: e.target.value })} maxLength={500} /></label>
        <label>{t(`genes.total.${g}` as never)}<select value={p.copies} onChange={e => set({ copies: e.target.value })}><option value="">{t("genes.unknown")}</option>{[0, 1, 2, 3, 4, 5, 6, 7, 8].map(n => <option key={n} value={n}>{n}</option>)}</select></label>
        {g !== "PMS2" && <label className="inline"><input type="checkbox" checked={p.phased} onChange={e => set({ phased: e.target.checked })} />{t("genes.phased")}</label>}</div>
        <p className="muted">{t("genes.sideHelp")}</p><datalist id={`known-${g}`}><option value="deletion" />{(offer.known[g] ?? []).map(n => <option key={n} value={n} />)}</datalist></fieldset>; })}
    {way === "form" && hasHba && examined && <>{variants.map((v, i) => <div className="m10-form-grid" key={i}>
      <label>{t("genes.variant")}<input dir="ltr" list="hba-variants" value={v.name} onChange={e => setVariants(x => x.map((y, j) => j === i ? { ...y, name: e.target.value } : y))} placeholder="c.427T>C" /></label>
      <label>{t("genes.onCopies")}<select value={v.copies} onChange={e => setVariants(x => x.map((y, j) => j === i ? { ...y, copies: e.target.value } : y))}>{[1, 2, 3, 4].map(n => <option key={n}>{n}</option>)}</select></label>
      <button type="button" className="secondary small" onClick={() => setVariants(x => x.filter((_y, j) => j !== i))}>{t("cnv.remove")}</button></div>)}
      <datalist id="hba-variants">{offer.variants.map(v => <option key={v.name} value={v.name}>{v.label}</option>)}</datalist>
      <button type="button" className="secondary small" onClick={() => setVariants(x => [...x, { name: "", copies: "1" }])}>{t("genes.addVariant")}</button></>}
    {way === "file" && askSample && <label className="inline"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />{t("genes.confirmSample")}</label>}
    {message && <div className="notice error-notice" role="alert">{say(message)}</div>}
    {!specimenId && <p className="muted">{t("workspace.selectSpecimen")}</p>}
    <div className="actions-row"><button type="button" className="primary" disabled={disabled || busy || !specimenId || !ready} onClick={() => void add()}>{t("genes.start")}</button></div>
  </details>;
}
