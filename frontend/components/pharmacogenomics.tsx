"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "../lib/api-base";
import { apiJson } from "../lib/api-client";
import { getAccessToken } from "../lib/auth-client";
import { useLanguage } from "../lib/i18n";
import { refusalText } from "../lib/server-text";

type Gene = { gene: string; result: string; category: string; text: string[]; doubtful: boolean };
type Advice = { medicine: string; population: string; text: string; why: string; strength: string; genes: string[]; not_examined: string[]; source: string };
type Usual = { text: string; population: string; medicines: string[]; not_examined: string[]; source: string };
type Result = { source: string | null; version: string | null; genes: Gene[]; change: Advice[]; usual: Usual[]; no_advice: string[]; uncertain: string[] };

/** Genotypes and the advice of CPIC, on the Variants page. The advice stays in English, word for word. */
export function PgxResult({ analysisId, refreshKey }: { analysisId: string; refreshKey: string }) {
  const { t, say } = useLanguage();
  const [data, setData] = useState<Result | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!refreshKey) { setData(null); return; }
    let live = true;
    apiJson<Result>(`/analyses/${analysisId}/pharmacogenomics`).then(d => { if (live) { setData(d); setError(""); } }).catch(e => { if (live) setError((e as Error).message); });
    return () => { live = false; };
  }, [analysisId, refreshKey]);
  const missing = (genes: string[]) => genes.length > 0 && <p className="muted">{t("pgx.notExamined")}: <bdi>{genes.join(", ")}</bdi></p>;
  return <section className="panel"><div className="panel-head"><div className="section-kicker">{t("pgx.title")}</div></div>
    {error && <div className="notice error-notice" role="alert">{error}</div>}
    {data && <><p className="muted">{t("genes.method")}: <bdi>{data.source ?? "—"}</bdi> · <bdi>{data.version}</bdi></p>
      <div className="table-scroll"><table className="sl-table cnv-table"><thead><tr><th>{t("review.gene")}</th><th>{t("genes.result")}</th><th>{t("genes.meaning")}</th></tr></thead>
        <tbody>{data.genes.map(g => <tr key={g.gene}><td><strong><bdi>{g.gene}</bdi></strong></td><td><bdi dir="ltr">{g.result}</bdi></td>
          <td><span className={`badge ${g.category === "USUAL" ? "success" : "warning"}`}>{t(`genes.category.${g.category}` as never)}</span>{g.text.map(x => <p key={x}>{say(x)}</p>)}</td></tr>)}</tbody></table></div>
      <h3>{t("pgx.change")} ({new Set(data.change.map(c => c.medicine)).size})</h3>
      {data.change.length === 0 ? <p className="muted">{t("pgx.noChange")}</p> : <div className="table-scroll"><table className="sl-table cnv-table"><thead><tr><th>{t("pgx.medicine")}</th><th>{t("pgx.advice")}</th><th>{t("pgx.strength")}</th></tr></thead>
        <tbody>{data.change.map((c, i) => <tr key={i}><td><strong><bdi>{c.medicine}</bdi></strong>{c.population && <p>{say(c.population)}</p>}<p className="muted"><bdi>{c.genes.join(", ")}</bdi></p></td>
          <td><div dir="ltr" lang="en"><p>{c.text}</p>{c.why && <p className="muted">{c.why}</p>}</div>{missing(c.not_examined)}</td><td>{t(`pgx.strength.${c.strength}` as never)}</td></tr>)}</tbody></table></div>}
      {data.uncertain.length > 0 && <p className="notice">{t("pgx.uncertain")}: <bdi dir="ltr">{data.uncertain.join(", ")}</bdi></p>}
      {data.usual.length > 0 && <details><summary>{t("pgx.usual")} ({new Set(data.usual.flatMap(u => u.medicines)).size})</summary><ul>{data.usual.map((u, i) => <li key={i}><strong><bdi>{u.medicines.join(", ")}</bdi></strong>{u.population && <> ({say(u.population)})</>}<div dir="ltr" lang="en">{u.text}</div>{missing(u.not_examined)}</li>)}</ul></details>}
      {data.no_advice.length > 0 && <p className="muted">{t("pgx.noAdvice")}: <bdi dir="ltr">{data.no_advice.join(", ")}</bdi></p>}
      <p className="muted">{t("pgx.quoted")}</p></>}</section>;
}

type Offer = { turned_on: boolean; licensed: boolean; version: string; genes: Array<{ gene: string; alleles: string[] }> };

/** Add genotypes (a caller's file, or typed in) and start their analysis. */
export function AddPgxResult({ caseId, specimenId, assayId, disabled, onStarted }: { caseId: string; specimenId: string; assayId: string; disabled: boolean; onStarted: (analysisId: string) => void }) {
  const { t, say } = useLanguage();
  const [offer, setOffer] = useState<Offer | null>(null);
  const [genes, setGenes] = useState<string[]>([]);
  const [way, setWay] = useState<"file" | "form">("file");
  const [file, setFile] = useState<File | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [askSample, setAskSample] = useState(false);
  const [method, setMethod] = useState("");
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => { apiJson<Offer>("/pharmacogenomics/availability").then(setOffer).catch(() => setOffer(null)); }, []);
  if (!offer?.turned_on || !offer.licensed) return null;
  const all = offer.genes.map(g => g.gene);
  const ready = genes.length > 0 && (way === "file" ? Boolean(file) && (!askSample || confirmed) : method.trim().length >= 3 && genes.every(g => typed[g]?.trim()));
  const add = async () => {
    setBusy(true); setMessage("");
    try {
      let added: { artifact_id: string };
      if (way === "file") {
        const form = new FormData(); form.append("file", file!); form.append("specimen_id", specimenId); form.append("sample_confirmed", String(confirmed)); form.append("genes", genes.join(","));
        const token = await getAccessToken();
        const response = await fetch(`${API_BASE}/cases/${caseId}/pharmacogenomics/file`, { method: "POST", body: form, headers: token ? { Authorization: `Bearer ${token}` } : {} });
        const body = await response.json().catch(() => null);
        if (body?.detail?.code === "SAMPLE_NOT_NAMED") setAskSample(true);
        if (!response.ok) throw new Error(refusalText(body, response.status));
        added = body;
      } else added = await apiJson(`/cases/${caseId}/pharmacogenomics/entered`, { method: "POST", body: JSON.stringify({
        specimen_id: specimenId, method: method.trim(), genotypes: Object.fromEntries(genes.map(g => [g, typed[g].trim()])) }) });
      const made = await apiJson<{ analysis_id: string }>(`/cases/${caseId}/analyses`, { method: "POST", body: JSON.stringify({
        input_artifact_id: added.artifact_id, assay_id: assayId || null, analysis_type: "VARIANT_INTERPRETATION", workflow_id: "pgx-v1", workflow_version: "1", reference_build: "GRCh38" }) });
      await apiJson(`/analyses/${made.analysis_id}/start`, { method: "POST" });
      onStarted(made.analysis_id);
    } catch (e) { setMessage((e as Error).message); }
    finally { setBusy(false); }
  };
  const example = (gene: string) => gene === "HLA-A" ? "*02:01/*31:01" : gene === "HLA-B" ? "*08:01/*57:01" : gene === "DPYD" ? "Reference/c.1905+1G>A" : gene === "MT-RNR1" ? "m.1555A>G" : gene === "G6PD" ? "B (reference)" : gene === "RYR1" || gene === "CACNA1S" ? "Reference/Reference" : gene === "VKORC1" ? "rs9923231 variant (T)/rs9923231 reference (C)" : gene === "ABCG2" ? "rs2231142 reference (G)/rs2231142 variant (T)" : "*1/*2";
  return <details className="gene-result pgx-result"><summary>{t("pgx.add")}</summary>
    <p className="muted">{t("pgx.addHelp")}</p>
    <fieldset className="gene-choice"><legend>{t("genes.ordered")}</legend>
      <label className="inline"><input type="checkbox" checked={genes.length === all.length} onChange={e => setGenes(e.target.checked ? all : [])} />{t("pgx.allGenes")}</label>
      {all.map(g => <label className="inline" key={g}><input type="checkbox" checked={genes.includes(g)} onChange={e => setGenes(x => e.target.checked ? [...x, g] : x.filter(y => y !== g))} /><bdi>{g}</bdi></label>)}</fieldset>
    <div className="m10-form-grid">
      <label>{t("genes.way")}<select value={way} onChange={e => { setWay(e.target.value as "file" | "form"); setMessage(""); }}><option value="file">{t("genes.wayFile")}</option><option value="form">{t("genes.wayForm")}</option></select></label>
      {way === "file" ? <label>{t("genes.file")}<input type="file" accept=".json,.tsv,.txt" onChange={e => { setFile(e.target.files?.[0] ?? null); setAskSample(false); setConfirmed(false); setMessage(""); }} /></label>
        : <label>{t("genes.method")}<input value={method} onChange={e => setMethod(e.target.value)} maxLength={200} /></label>}
      {way === "form" && offer.genes.filter(g => genes.includes(g.gene)).map(g => <label key={g.gene}><bdi>{g.gene}</bdi><input dir="ltr" value={typed[g.gene] ?? ""} onChange={e => setTyped(x => ({ ...x, [g.gene]: e.target.value }))} maxLength={300} placeholder={example(g.gene)} /></label>)}
    </div>
    {way === "form" && <p className="muted">{t("pgx.formHelp")}</p>}
    {way === "file" && askSample && <label className="inline"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />{t("genes.confirmSample")}</label>}
    {message && <div className="notice error-notice" role="alert">{say(message)}</div>}
    {!specimenId && <p className="muted">{t("workspace.selectSpecimen")}</p>}
    <div className="actions-row"><button type="button" className="primary" disabled={disabled || busy || !specimenId || !ready} onClick={() => void add()}>{t("genes.start")}</button></div>
  </details>;
}
