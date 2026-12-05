"use client";

import { useEffect, useState } from "react";
import { apiJson, prettyLabel } from "../../../../lib/api-client";
import { useLanguage } from "../../../../lib/i18n";

type Gaps = { threshold_pct: number; panels: { name: string; version: string }[]; genes_in_scope: number; genes_with_coverage: number; below_threshold: { gene: string; pct_bases_at_min_depth: number; min_depth: number; mean_depth: number | null }[]; not_reported: string[] };

export default function QualityPage() {
  const { t } = useLanguage();
  const [analysisId, setAnalysisId] = useState("");
  const [quality, setQuality] = useState<any>(null);
  const [gaps, setGaps] = useState<Gaps | null>(null);
  const [threshold, setThreshold] = useState("100");
  const [minDepth, setMinDepth] = useState("20");
  const [message, setMessage] = useState("");
  const [identity, setIdentity] = useState<any>(null);
  const [maxTrioError, setMaxTrioError] = useState("");

  const load = async (id = analysisId) => {
    if (!id) return;
    try {
      setQuality(await apiJson(`/analyses/${id}/quality`));
      setGaps(await apiJson(`/analyses/${id}/quality/coverage-gaps?threshold_pct=${encodeURIComponent(threshold || "100")}`));
      setIdentity(await apiJson(`/analyses/${id}/quality/sample-identity`));
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  useEffect(() => { const id = window.localStorage.getItem("siraloom.analysis_id") ?? ""; setAnalysisId(id); if (id) void load(id); else setMessage(t("triage.noAnalysis")); }, []);

  const upload = async (file: File | undefined) => {
    if (!file || !analysisId) return;
    setMessage("");
    try {
      const rows = (await file.text()).split(/\r?\n/).map(l => l.trim()).filter(l => l && !/^gene[\t,]/i.test(l) && !l.startsWith("#"))
        .map(l => l.split(/[\t,]/)).map(([gene, pct, mean]) => ({ gene, pct_bases_at_min_depth: Number(pct), mean_depth: mean ? Number(mean) : null }));
      const result = await apiJson(`/analyses/${analysisId}/quality/gene-coverage`, { method: "POST", body: JSON.stringify({ min_depth: Number(minDepth), rows }) });
      setMessage(`${result.genes_recorded} ${t("quality.genesRecorded")}`); await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  const runIdentity = async () => {
    if (!analysisId) return;
    try {
      await apiJson(`/analyses/${analysisId}/quality/sample-identity`, { method: "POST", body: JSON.stringify({ max_trio_error_rate: maxTrioError ? Number(maxTrioError) : null }) });
      setMessage(t("quality.identityQueued"));
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  const badge = (status: string) => status === "CONSISTENT" ? "success" : status === "DISCORDANT" || status === "INCONSISTENT" ? "danger" : "active";

  const current = (quality?.assessments ?? []).find((a: any) => a.is_current);
  return (
    <section className="page-stack">
      <header className="page-header"><div className="section-kicker">{t("quality.kicker")}</div><h1>{t("quality.title")}</h1><p>{t("quality.lead")}</p></header>
      {message && <p className="form-message" role="status">{message}</p>}
      <div className="triage-filters">
        <section className="panel"><h3>{t("quality.gate")}</h3>
          {current ? <><p><span className={`badge ${current.clinical_gate_status === "PASS" ? "success" : current.clinical_gate_status === "FAIL" ? "danger" : "active"}`}>{prettyLabel(current.clinical_gate_status)}</span> {current.profile_name} {current.profile_version}</p>
            <ul>{(current.evaluated_rules ?? []).map((r: any, i: number) => <li key={i}>{r.metric}: {String(r.value ?? "—")} {r.direction} {String(r.threshold)} → {prettyLabel(r.status)}</li>)}</ul></> : <p>{t("quality.noAssessment")}</p>}
          <h4>{t("quality.observations")}</h4>
          <ul>{(quality?.observations ?? []).filter((o: any) => o.metric_name !== "GENE_PCT_BASES_AT_MIN_DEPTH").map((o: any) => <li key={o.id}>{o.metric_name}: {String(o.metric_value ?? "—")} {o.metric_unit ?? ""} <small>({o.source})</small></li>)}</ul>
        </section>
        <section className="panel"><h3>{t("quality.coverageImport")}</h3>
          <p><small>{t("quality.coverageHelp")}</small></p>
          <label>{t("quality.minDepth")}<input inputMode="numeric" value={minDepth} onChange={e => setMinDepth(e.target.value)} /></label>
          <label>{t("quality.coverageFile")}<input type="file" accept=".tsv,.csv,.txt" onChange={e => void upload(e.target.files?.[0])} /></label>
        </section>
      </div>
      <section className="panel">
        <div className="panel-head"><h3>{t("quality.identity")}</h3>
          <span><label className="inline">{t("quality.maxTrioError")} <input style={{ width: 80 }} value={maxTrioError} onChange={e => setMaxTrioError(e.target.value)} placeholder="0.02" /></label>
          <button className="button" type="button" onClick={() => void runIdentity()}>{t("quality.runIdentity")}</button></span></div>
        <p><small>{t("quality.identityHelp")}</small></p>
        {identity?.sex_check?.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>{t("quality.sample")}</th><th>{t("quality.recordedSex")}</th><th>{t("quality.inferredSex")}</th><th>{t("quality.xSites")}</th><th>{t("quality.status")}</th></tr></thead>
          <tbody>{identity.sex_check.map((r: any) => <tr key={r.sample}><td>{r.sample}</td><td>{prettyLabel(r.recorded_sex ?? "—")}</td><td>{prettyLabel(r.inferred_sex)}</td><td>{r.x_sites}</td><td><span className={`badge ${badge(r.status)}`}>{prettyLabel(r.status)}</span></td></tr>)}</tbody></table></div> : <p>{t("quality.noIdentity")}</p>}
        {identity?.trio_check && <p>{t("quality.trio")}: {identity.trio_check.child} / {identity.trio_check.father} / {identity.trio_check.mother} — {identity.trio_check.mendelian_errors} {t("quality.mendelianErrors")} ({identity.trio_check.error_rate ?? "—"}) <span className={`badge ${badge(identity.trio_check.status)}`}>{prettyLabel(identity.trio_check.status)}</span></p>}
      </section>
      {gaps && <section className="panel">
        <div className="panel-head"><h3>{t("quality.coverageGaps")}</h3>
          <label className="inline">{t("quality.threshold")} <input style={{ width: 80 }} value={threshold} onChange={e => setThreshold(e.target.value)} onBlur={() => void load()} />%</label></div>
        <p>{gaps.panels.length ? gaps.panels.map(p => `${p.name} v${p.version}`).join(", ") : t("quality.noPanel")} · {gaps.genes_with_coverage}/{gaps.genes_in_scope} {t("quality.genesWithCoverage")}</p>
        {gaps.below_threshold.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>{t("triage.col.gene")}</th><th>% ≥ {t("quality.minDepth")}</th><th>{t("quality.meanDepth")}</th></tr></thead>
          <tbody>{gaps.below_threshold.map(g => <tr key={g.gene}><td><strong>{g.gene}</strong></td><td>{g.pct_bases_at_min_depth.toFixed(1)}% (≥{g.min_depth}x)</td><td>{g.mean_depth ?? "—"}</td></tr>)}</tbody></table></div> : <p><span className="badge success">{t("quality.noGaps")}</span></p>}
        {gaps.not_reported.length > 0 && <p><strong>{t("quality.notReported")}:</strong> {gaps.not_reported.join(", ")}</p>}
        <small>{t("quality.reportNote")}</small>
      </section>}
    </section>
  );
}
