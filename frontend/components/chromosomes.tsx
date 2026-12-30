"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "../lib/api-base";
import { apiJson } from "../lib/api-client";
import { getAccessToken } from "../lib/auth-client";
import { useLanguage } from "../lib/i18n";
import { refusalText } from "../lib/server-text";

type Offer = { turned_on: boolean; licensed: boolean; chromosomes: string[]; karyotypes: string[] };
type Change = { chromosome: string; copies: string; percent: string };
type Line = { karyotype: string; percent: string };
const share = (v: string) => { const n = Number(v); return v.trim() !== "" && n >= 1 && n <= 100; };

/** Add a result about the number of chromosomes (a caller's file, or typed in) and start its analysis. */
export function AddChromosomeResult({ caseId, specimenId, assayId, disabled, onStarted }: { caseId: string; specimenId: string; assayId: string; disabled: boolean; onStarted: (analysisId: string) => void }) {
  const { t, say } = useLanguage();
  const [offer, setOffer] = useState<Offer | null>(null);
  const [way, setWay] = useState<"file" | "form">("file");
  const [file, setFile] = useState<File | null>(null);
  const [sex, setSex] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [askSample, setAskSample] = useState(false);
  const [method, setMethod] = useState("");
  const [examined, setExamined] = useState("ALL");
  const [changes, setChanges] = useState<Change[]>([]);
  const [lines, setLines] = useState<Line[]>([{ karyotype: "", percent: "100" }]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => { apiJson<Offer>("/chromosomes/availability").then(setOffer).catch(() => setOffer(null)); }, []);
  if (!offer?.turned_on || !offer.licensed) return null;
  const choices = examined === "13_18_21" ? ["13", "18", "21"] : offer.chromosomes;
  const total = lines.reduce((sum, l) => sum + Number(l.percent), 0);
  const sexReady = !sex || (lines.every(l => l.karyotype && share(l.percent)) && Math.abs(total - 100) < 0.5);
  const ready = way === "file" ? Boolean(file) && (!askSample || confirmed)
    : method.trim().length >= 3 && (examined !== "NONE" || sex) && sexReady && (examined === "NONE" || changes.every(c => choices.includes(c.chromosome) && share(c.percent)));
  const add = async () => {
    setBusy(true); setMessage("");
    try {
      let added: { artifact_id: string };
      if (way === "file") {
        const form = new FormData(); form.append("file", file!); form.append("specimen_id", specimenId); form.append("sample_confirmed", String(confirmed)); form.append("sex_chromosomes", String(sex));
        const token = await getAccessToken();
        const response = await fetch(`${API_BASE}/cases/${caseId}/chromosomes/file`, { method: "POST", body: form, headers: token ? { Authorization: `Bearer ${token}` } : {} });
        const body = await response.json().catch(() => null);
        if (body?.detail?.code === "SAMPLE_NOT_NAMED") setAskSample(true);
        if (!response.ok) throw new Error(refusalText(body, response.status));
        added = body;
      } else added = await apiJson(`/cases/${caseId}/chromosomes/entered`, { method: "POST", body: JSON.stringify({
        specimen_id: specimenId, method: method.trim(), examined,
        changes: examined === "NONE" ? [] : changes.map(c => ({ chromosome: c.chromosome, copies: Number(c.copies), percent: Number(c.percent) })),
        sex_lines: sex ? lines.map(l => ({ karyotype: l.karyotype, percent: Number(l.percent) })) : [] }) });
      const made = await apiJson<{ analysis_id: string }>(`/cases/${caseId}/analyses`, { method: "POST", body: JSON.stringify({
        input_artifact_id: added.artifact_id, assay_id: assayId || null, analysis_type: "VARIANT_INTERPRETATION", workflow_id: "chromosomes-v1", workflow_version: "1", reference_build: "GRCh38" }) });
      await apiJson(`/analyses/${made.analysis_id}/start`, { method: "POST" });
      onStarted(made.analysis_id);
    } catch (e) { setMessage((e as Error).message); }
    finally { setBusy(false); }
  };
  const change = (i: number, v: Partial<Change>) => setChanges(x => x.map((y, j) => j === i ? { ...y, ...v } : y));
  const line = (i: number, v: Partial<Line>) => setLines(x => x.map((y, j) => j === i ? { ...y, ...v } : y));
  return <details className="gene-result chromosome-result"><summary>{t("chromosomes.add")}</summary>
    <p className="muted">{t("chromosomes.addHelp")}</p>
    <label className="inline"><input type="checkbox" checked={sex} onChange={e => setSex(e.target.checked)} />{t("chromosomes.sexOrdered")}</label>
    <div className="m10-form-grid">
      <label>{t("genes.way")}<select value={way} onChange={e => { setWay(e.target.value as "file" | "form"); setMessage(""); }}><option value="file">{t("genes.wayFile")}</option><option value="form">{t("genes.wayForm")}</option></select></label>
      {way === "file" ? <label>{t("genes.file")}<input type="file" accept=".gz,.vcf,.csv,.tsv,.txt" onChange={e => { setFile(e.target.files?.[0] ?? null); setAskSample(false); setConfirmed(false); setMessage(""); }} /></label>
        : <><label>{t("genes.method")}<input value={method} onChange={e => setMethod(e.target.value)} maxLength={200} placeholder={t("chromosomes.methodExample")} /></label>
          <label>{t("chromosomes.examined")}<select value={examined} onChange={e => { setExamined(e.target.value); setChanges([]); }}><option value="ALL">{t("chromosomes.all")}</option><option value="13_18_21">13, 18, 21</option><option value="NONE">{t("chromosomes.none")}</option></select></label></>}
    </div>
    {way === "form" && examined !== "NONE" && <fieldset><legend>{t("chromosomes.changes")}</legend>
      {!changes.length && <p className="muted">{t("chromosomes.noChanges")}</p>}
      {changes.map((c, i) => <div className="m10-form-grid" key={i}>
        <label>{t("chromosomes.chromosome")}<select value={c.chromosome} onChange={e => change(i, { chromosome: e.target.value })}>{choices.map(n => <option key={n}>{n}</option>)}</select></label>
        <label>{t("chromosomes.copies")}<select value={c.copies} onChange={e => change(i, { copies: e.target.value })}>{["1", "3", "4"].map(n => <option key={n}>{n}</option>)}</select></label>
        <label>{t("chromosomes.percent")}<input type="number" min={1} max={100} value={c.percent} onChange={e => change(i, { percent: e.target.value })} /></label>
        <button type="button" className="secondary small" onClick={() => setChanges(x => x.filter((_y, j) => j !== i))}>{t("cnv.remove")}</button></div>)}
      <button type="button" className="secondary small" onClick={() => setChanges(x => [...x, { chromosome: choices[choices.length === 3 ? 2 : 20], copies: "3", percent: "100" }])}>{t("chromosomes.addChange")}</button></fieldset>}
    {way === "form" && sex && <fieldset><legend>{t("chromosomes.sexLines")}</legend>
      {lines.map((l, i) => <div className="m10-form-grid" key={i}>
        <label>{t("chromosomes.karyotype")}<select dir="ltr" value={l.karyotype} onChange={e => line(i, { karyotype: e.target.value })}><option value="">—</option>{offer.karyotypes.map(k => <option key={k}>{k}</option>)}</select></label>
        <label>{t("chromosomes.percent")}<input type="number" min={1} max={100} value={l.percent} onChange={e => line(i, { percent: e.target.value })} /></label>
        {lines.length > 1 && <button type="button" className="secondary small" onClick={() => setLines(x => x.filter((_y, j) => j !== i))}>{t("cnv.remove")}</button>}</div>)}
      <button type="button" className="secondary small" disabled={lines.length >= 4} onClick={() => setLines(x => [...x, { karyotype: "", percent: "" }])}>{t("chromosomes.addLine")}</button></fieldset>}
    {way === "file" && askSample && <label className="inline"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />{t("genes.confirmSample")}</label>}
    {message && <div className="notice error-notice" role="alert">{say(message)}</div>}
    {!specimenId && <p className="muted">{t("workspace.selectSpecimen")}</p>}
    <div className="actions-row"><button type="button" className="primary" disabled={disabled || busy || !specimenId || !ready} onClick={() => void add()}>{t("genes.start")}</button></div>
  </details>;
}
