"use client";

import { useLive } from "../../../../lib/live";
import { PANEL_ADMIN_ROLES } from "../../../../lib/my-role";
import { RoleFence } from "../../../../components/role-fence";
import { refusalText } from "../../../../lib/server-text";
import { FormEvent, useEffect, useState } from "react";
import { getAccessToken } from "../../../../lib/auth-client";
import { API_BASE } from "../../../../lib/api-base";
import { useLanguage } from "../../../../lib/i18n";

type Panel = { panel_id: string; source: string; source_panel_id: string; name: string; version: string; gene_count: number; green_gene_count: number; content_sha256: string };

async function api(path: string, init?: RequestInit) {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(refusalText(body, response.status));
  return body;
}

export default function PanelsPage() {
  const { t, say } = useLanguage();
  const [panels, setPanels] = useState<Panel[]>([]);
  const [caseId, setCaseId] = useState("");
  const [casePanels, setCasePanels] = useState<string[]>([]);
  const [source, setSource] = useState("PANELAPP_GE");
  const [panelId, setPanelId] = useState("");
  const [version, setVersion] = useState("");
  const [document, setDocument] = useState<object | null>(null);
  const [labName, setLabName] = useState("");
  const [labVersion, setLabVersion] = useState("");
  const [labGenes, setLabGenes] = useState("");
  const [keepUnknown, setKeepUnknown] = useState(false);
  const [askUnknown, setAskUnknown] = useState(false);
  const [caseName, setCaseName] = useState("");
  const [shown, setShown] = useState<{ id: string; genes: Array<{ symbol: string; confidence_level: number; given_as?: string }> } | null>(null);
  const [message, setMessage] = useState("");

  const reload = async () => {
    setPanels(await api("/gene-panels"));
    const storedCase = window.localStorage.getItem("siraloom.case_id") ?? "";
    setCaseId(storedCase);
    if (storedCase) api(`/cases/${storedCase}`).then(c => setCaseName(c.case_identifier ?? c.case?.case_identifier ?? "")).catch(() => setCaseName(""));
    if (storedCase) setCasePanels(((await api(`/cases/${storedCase}/gene-panels`)).panels ?? []).map((p: { panel_id: string }) => p.panel_id));
  };
  useEffect(() => { reload().catch(e => setMessage(e instanceof Error ? e.message : String(e))); }, []);
  useLive(() => reload().catch(() => undefined), 30);

  const importPanelApp = async (event: FormEvent) => {
    event.preventDefault(); setMessage("");
    if (!/^\s*\d+\s*$/.test(panelId)) { setMessage(t("panels.idIsNumber")); return; }
    try {
      const panel = await api("/gene-panels/panelapp", { method: "POST", body: JSON.stringify({ source, panel_id: Number(panelId), version: version || null, document }) });
      setMessage(`${panel.name} v${panel.version}: ${t("panels.greenGenes")} ${panel.green_gene_count}`); await reload();
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  const createLabPanel = async (event: FormEvent) => {
    event.preventDefault(); setMessage("");
    try {
      const genes = labGenes.split(/[\s,;]+/).filter(Boolean);
      const panel = await api("/gene-panels/laboratory", { method: "POST", body: JSON.stringify({ name: labName, version: labVersion, genes, accept_unknown: keepUnknown }) });
      const renamed = (panel.renamed ?? []).map((r: { from: string; to: string }) => `${r.from} → ${r.to}`).join(", ");
      setMessage(`${panel.name} v${panel.version}: ${t("panels.genesStored")} ${panel.gene_count}${renamed ? ` · ${t("panels.renamed")}: ${renamed}` : ""}`);
      setLabName(""); setLabVersion(""); setLabGenes(""); setKeepUnknown(false); setAskUnknown(false); await reload();
    } catch (e) { const text = e instanceof Error ? e.message : String(e); setMessage(text); setAskUnknown(text.includes("HGNC")); }
  };
  const useForCase = async (id: string) => {
    try { await api(`/cases/${caseId}/gene-panels`, { method: "POST", body: JSON.stringify({ panel_id: id }) }); await reload(); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  const removeFromCase = async (id: string) => {
    try { await api(`/cases/${caseId}/gene-panels/${id}`, { method: "DELETE" }); await reload(); setMessage(t("panels.removedFromCase")); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  const showGenes = async (id: string) => {
    if (shown?.id === id) { setShown(null); return; }
    try { setShown({ id, genes: (await api(`/gene-panels/${id}`)).genes ?? [] }); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  return (
    <section className="page-stack">
      <header className="page-header"><div className="section-kicker">{t("panels.kicker")}</div><h1>{t("panels.title")}</h1><p>{t("panels.lead")}</p></header>
      {message && <p className="form-message" role="status">{say(message)}</p>}
      <section className="panel">
        <h3>{t("panels.library")}</h3>
        {caseName && <p className="muted">{t("panels.currentCase")}: <bdi>{caseName}</bdi></p>}
        <div className="table-scroll"><table className="sl-table"><thead><tr><th>{t("panels.name")}</th><th>{t("panels.source")}</th><th>{t("panels.version")}</th><th>{t("panels.greenOfAll")}</th><th /></tr></thead>
          <tbody>{panels.length === 0 && <tr><td colSpan={5} className="muted">{t("panels.none")}</td></tr>}{panels.map(p => <tr key={p.panel_id}><td><strong>{p.name}</strong></td><td>{p.source === "LABORATORY" ? t("panels.ownPanel") : `${p.source === "PANELAPP_AU" ? "PanelApp Australia" : "PanelApp"} ${p.source_panel_id}`}</td><td>{p.version}</td><td>{p.green_gene_count} / {p.gene_count}</td>
            <td>{caseId ? (casePanels.includes(p.panel_id) ? <><span className="badge success">{t("panels.selected")}</span> <RoleFence quiet><button className="text-button" onClick={() => removeFromCase(p.panel_id)}>{t("panels.removeFromCase")}</button></RoleFence></> : <RoleFence quiet><button className="text-button" onClick={() => useForCase(p.panel_id)}>{t("panels.useForCase")}</button></RoleFence>) : null} <button className="text-button" aria-expanded={shown?.id === p.panel_id} onClick={() => showGenes(p.panel_id)}>{t("panels.showGenes")}</button></td></tr>)}</tbody></table></div>
        {shown && <div className="panel-genes" dir="ltr"><strong>{panels.find(p => p.panel_id === shown.id)?.name}</strong> <small>{[3, 2, 1, 0].map(level => {
          const genes = shown.genes.filter(g => level === 0 ? g.confidence_level < 1 : level === 3 ? g.confidence_level >= 3 : g.confidence_level === level);
          return genes.length ? <span key={level} style={{ display: "block", marginTop: 6 }}><strong>{t(`panels.level${level}` as "panels.level3")} ({genes.length}):</strong> {genes.map(g => g.symbol + (g.given_as ? ` (${g.given_as})` : "")).join(", ")}</span> : null; })}</small></div>}
      </section>
      <RoleFence roles={PANEL_ADMIN_ROLES}><div className="panels-forms">
        <form className="panel" onSubmit={importPanelApp}>
          <h3>{t("panels.importTitle")}</h3>
          <label>{t("panels.source")}<select value={source} onChange={e => setSource(e.target.value)}><option value="PANELAPP_GE">PanelApp (Genomics England)</option><option value="PANELAPP_AU">PanelApp Australia</option></select></label>
          <label>{t("panels.panelId")}<input inputMode="numeric" value={panelId} onChange={e => setPanelId(e.target.value)} required /></label>
          <label>{t("panels.version")}<input value={version} onChange={e => setVersion(e.target.value)} placeholder={t("panels.latest")} /></label>
          <label>{t("panels.offlineFile")}<input type="file" accept="application/json" onChange={async e => { const field = e.target, f = field.files?.[0]; try { setDocument(f ? JSON.parse(await f.text()) : null); setMessage(""); } catch { setDocument(null); field.value = ""; setMessage(t("panels.badFile")); } }} /></label>
          <button className="button">{t("panels.import")}</button>
        </form>
        <form className="panel" onSubmit={createLabPanel}>
          <h3>{t("panels.labTitle")}</h3>
          <label>{t("panels.name")}<input value={labName} onChange={e => setLabName(e.target.value)} required /></label>
          <label>{t("panels.version")}<input value={labVersion} onChange={e => setLabVersion(e.target.value)} required /></label>
          <label>{t("panels.genes")}<textarea rows={4} value={labGenes} onChange={e => setLabGenes(e.target.value)} required placeholder="MYH7 MYBPC3 TNNT2" /></label>
          {askUnknown && <label className="checkbox-row"><input type="checkbox" checked={keepUnknown} onChange={e => setKeepUnknown(e.target.checked)} /> {t("panels.keepUnknown")}</label>}
          <button className="button">{t("panels.create")}</button>
        </form>
      </div></RoleFence>
    </section>
  );
}
