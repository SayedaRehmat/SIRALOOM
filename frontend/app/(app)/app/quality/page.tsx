"use client";

import { RoleFence } from "../../../../components/role-fence";
import Link from "next/link";
import { qcMetricName } from "../../../../lib/qc-metric";
import { useEffect, useState } from "react";
import { apiJson, prettyLabel } from "../../../../lib/api-client";
import { useLanguage } from "../../../../lib/i18n";
import { RecordsInFile } from "../../../../components/records-in-file";

type Gaps = { threshold_pct: number; panels: { name: string; version: string }[]; genes_in_scope: number; genes_with_coverage: number; below_threshold: { gene: string; pct_bases_at_min_depth: number; min_depth: number; mean_depth: number | null }[]; not_reported: string[] };

export default function QualityPage() {
  const { t, say } = useLanguage();
  const [analysisId, setAnalysisId] = useState("");
  const [quality, setQuality] = useState<any>(null);
  const [gaps, setGaps] = useState<Gaps | null>(null);
  const [threshold, setThreshold] = useState("100");
  const [minDepth, setMinDepth] = useState("20");
  const [message, setMessage] = useState("");
  const [identity, setIdentity] = useState<any>(null);
  const [maxTrioError, setMaxTrioError] = useState("");
  // The limits of the allele-balance screen. Empty means the program's default, which is not a laboratory's validation.
  const [maxHetOutlier, setMaxHetOutlier] = useState("");
  const [maxHomAltLow, setMaxHomAltLow] = useState("");
  const [metricName, setMetricName] = useState("");
  const [metricValue, setMetricValue] = useState("");
  const [metricSource, setMetricSource] = useState("");
  const [reviewNote, setReviewNote] = useState("");
  const [earlier, setEarlier] = useState<{ analysis_id: string | null; created_at: string | null; values: number } | null>(null);
  const [assays, setAssays] = useState<any[]>([]);
  const [assayId, setAssayId] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  useEffect(() => { apiJson("/assays").then(r => setAssays((r.assays ?? []).filter((a: any) => a.status === "ACTIVE"))).catch(() => undefined); }, []);
  const rules: any[] = quality?.assay?.configuration?.rules ?? [];
  const latest = (metric: string) => [...(quality?.observations ?? [])].reverse().find((o: any) => o.metric_name === metric)?.metric_value;

  // What is recorded beside the profile's own metrics and the per-gene coverage below.
  // The sample identity checks have their own section, with their result per person.
  const IDENTITY = ["SAMPLE_GENETIC_SEX_CHECK", "TRIO_MENDELIAN_ERROR_RATE", "ALLELE_BALANCE_CONTAMINATION_SCREEN", "GENOTYPE_FINGERPRINT_MATCH"];
  // A check that ran again adds a new value; the list shows the newest one of each metric and sample.
  const newest = new Map<string, any>((quality?.observations ?? []).map((o: any) => [`${o.metric_name}|${o.metadata?.sample ?? ""}`, o]));
  const others = [...newest.values()].filter((o: any) => o.metric_name !== "GENE_PCT_BASES_AT_MIN_DEPTH" && !IDENTITY.includes(o.metric_name) && !rules.some(r => r.metric === o.metric_name));

  const attach = async () => {
    try { await apiJson(`/analyses/${analysisId}/quality/assay`, { method: "PUT", body: JSON.stringify({ assay_id: assayId }) }); setMessage(t("quality.assayAttached")); await load(); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  // The values of the profile in one step: only what was typed is saved, then the gate is assessed on what is recorded.
  const saveProfileValues = async () => {
    const typed = Object.entries(values).filter(([, v]) => v.trim() !== "");
    if (typed.some(([, v]) => !Number.isFinite(Number(v)))) { setMessage(t("quality.numbersOnly")); return; }
    try {
      for (const [metric, v] of typed) await apiJson(`/analyses/${analysisId}/quality/observations`, { method: "POST", body: JSON.stringify({ metric_name: metric, metric_value: Number(v), source: metricSource.trim() || "LAB_QC" }) });
      setValues({});
      const fresh = await apiJson(`/analyses/${analysisId}/quality`);
      setQuality(fresh); await assess(fresh);
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  const copyEarlier = async () => {
    try { const r = await apiJson(`/analyses/${analysisId}/quality/earlier/copy`, { method: "POST" }); await load(); setMessage(`${t("quality.earlierCopied")}: ${r.copied}`); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  const copied = (quality?.observations ?? []).some((o: any) => o.metadata?.copied_from_analysis_id);

  const recordMetric = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!analysisId || !metricName.trim() || metricValue.trim() === "" || !Number.isFinite(Number(metricValue))) return;
    try {
      await apiJson(`/analyses/${analysisId}/quality/observations`, { method: "POST", body: JSON.stringify({ metric_name: metricName.trim(), metric_value: Number(metricValue), source: metricSource.trim() || "LAB_QC" }) });
      setMetricValue(""); setMessage(t("quality.metricRecorded")); await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  const assess = async (source = quality) => {
    if (!analysisId) return;
    const metrics: Record<string, number | null> = {};
    for (const o of source?.observations ?? []) metrics[o.metric_name] = o.metric_value;
    try {
      const result = await apiJson(`/analyses/${analysisId}/quality/assess`, { method: "POST", body: JSON.stringify({ metrics, reviewer_note: reviewNote.trim() || null }) });
      setMessage(`${t("quality.assessed")}: ${prettyLabel(result.status)}`); setReviewNote(""); await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  const load = async (id = analysisId) => {
    if (!id) return;
    try {
      setQuality(await apiJson(`/analyses/${id}/quality`));
      setGaps(await apiJson(`/analyses/${id}/quality/coverage-gaps?threshold_pct=${encodeURIComponent(threshold || "100")}`));
      setIdentity(await apiJson(`/analyses/${id}/quality/sample-identity`));
      setEarlier(await apiJson(`/analyses/${id}/quality/earlier`));
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  useEffect(() => { const id = window.localStorage.getItem("siraloom.analysis_id") ?? ""; setAnalysisId(id); if (id) void load(id); else setMessage(t("triage.noAnalysis")); }, []);

  const upload = async (file: File | undefined) => {
    if (!file || !analysisId) return;
    setMessage("");
    try {
      if (/\.bed(\.gz)?$/i.test(file.name)) {
        // mosdepth --thresholds output: per-gene percentages are computed by the server from the base counts.
        const bytes = new Uint8Array(await file.arrayBuffer());
        let binary = "";
        for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
        const result = await apiJson(`/analyses/${analysisId}/quality/gene-coverage-file`, { method: "POST", body: JSON.stringify({ min_depth: Number(minDepth), content_base64: btoa(binary), file_format: "MOSDEPTH_THRESHOLDS" }) });
        setMessage(`${result.genes_recorded} ${t("quality.genesRecorded")}`); await load();
        return;
      }
      const rows = (await file.text()).split(/\r?\n/).map(l => l.trim()).filter(l => l && !/^gene[\t,]/i.test(l) && !l.startsWith("#"))
        .map(l => l.split(/[\t,]/)).map(([gene, pct, mean]) => ({ gene, pct_bases_at_min_depth: Number(pct), mean_depth: mean ? Number(mean) : null }));
      const wrong = rows.findIndex(r => !r.gene || !(r.pct_bases_at_min_depth >= 0 && r.pct_bases_at_min_depth <= 100));
      if (!rows.length || wrong >= 0) { setMessage(t("quality.coverageFormat").replace("{n}", String(wrong + 1))); return; }
      const result = await apiJson(`/analyses/${analysisId}/quality/gene-coverage`, { method: "POST", body: JSON.stringify({ min_depth: Number(minDepth), rows }) });
      setMessage(`${result.genes_recorded} ${t("quality.genesRecorded")}`); await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  const runIdentity = async () => {
    if (!analysisId) return;
    try {
      await apiJson(`/analyses/${analysisId}/quality/sample-identity`, { method: "POST", body: JSON.stringify({ max_trio_error_rate: maxTrioError ? Number(maxTrioError) : null, max_het_outlier_rate: maxHetOutlier ? Number(maxHetOutlier) : null, max_hom_alt_low_rate: maxHomAltLow ? Number(maxHomAltLow) : null }) });
      setMessage(t("quality.identityQueued"));
      const before = JSON.stringify(identity);
      for (let i = 0; i < 60; i++) {
        await new Promise(r => setTimeout(r, 3000));
        const fresh = await apiJson(`/analyses/${analysisId}/quality/sample-identity`);
        if (JSON.stringify(fresh) !== before) { setIdentity(fresh); setQuality(await apiJson(`/analyses/${analysisId}/quality`)); setMessage(t("quality.identityDone")); return; }
      }
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  const badge = (status: string) => status === "CONSISTENT" || status === "PASS" ? "success" : status === "DISCORDANT" || status === "INCONSISTENT" ? "danger" : "active";

  const current = (quality?.assessments ?? []).find((a: any) => a.is_current);
  return (
    <section className="page-stack">
      <header className="page-header"><div className="section-kicker">{t("quality.kicker")}</div><h1>{t("quality.title")}</h1><p>{t("quality.lead")}</p></header>
      {message && <p className="form-message" role="status">{message}</p>}
      {analysisId && <RecordsInFile analysisId={analysisId} />}
      <RoleFence><></></RoleFence><div className="panels-forms">
        <section className="panel"><h3>{t("quality.gate")}</h3>
          {quality?.assay ? <p className="muted">{quality.assay.name} {quality.assay.version}</p> : <><p className="muted">{t("quality.noAssay")}</p>
            {assays.length ? <div className="actions-row"><select aria-label={t("quality.chooseAssay")} value={assayId} onChange={e => setAssayId(e.target.value)}><option value="">{t("quality.chooseAssay")}</option>{assays.map(a => <option key={a.id} value={a.id}>{a.name} {a.version} · {a.assay_type}</option>)}</select>
              <button type="button" className="primary" disabled={!assayId} onClick={() => void attach()}>{t("quality.attachAssay")}</button></div>
              : <p><Link href="/app/assays">{t("quality.createAssay")}</Link></p>}</>}
          {current ? <><p><span className={`badge ${current.clinical_gate_status === "PASS" ? "success" : current.clinical_gate_status === "FAIL" ? "danger" : "active"}`}>{prettyLabel(current.clinical_gate_status)}</span></p>
            <table className="sl-table"><thead><tr><th>{t("assays.metric")}</th><th>{t("quality.value")}</th><th>{t("assays.rules")}</th><th>{t("quality.status")}</th></tr></thead>
              <tbody>{(current.evaluated_rules ?? []).map((r: any, i: number) => <tr key={i}><td>{qcMetricName(r.metric, t)}</td><td>{String(r.value ?? "—")}</td><td>{r.direction === "RANGE" ? `${r.minimum} – ${r.maximum}` : `${r.direction === "MIN" ? "≥" : r.direction === "MAX" ? "≤" : "="} ${r.threshold}`}</td><td><span className={`badge ${r.status === "PASS" ? "success" : r.status === "FAIL" ? "danger" : "active"}`}>{prettyLabel(r.status)}</span></td></tr>)}</tbody></table></> : (quality?.assessments ?? []).length ? <p className="danger-text">{t("quality.checkAgain")}</p> : <p>{t("quality.noAssessment")}</p>}
          {others.length > 0 && <><h4 className="settings-subhead">{t("quality.observations")}</h4><table className="sl-table"><tbody>{others.map((o: any) => <tr key={o.id}><td>{prettyLabel(o.metric_name)}{o.metadata?.sample ? ` · ${o.metadata.sample}` : ""}</td><td>{String(o.metric_value ?? prettyLabel(o.metadata?.status ?? o.status) ?? "—")} {o.metric_value == null ? "" : o.metric_unit ?? ""}</td><td className="muted">{o.source}</td></tr>)}</tbody></table></>}
          {earlier?.analysis_id && !copied && !current && <div className="earlier-decisions"><p>{t("quality.earlierHelp")}</p>
            <RoleFence quiet><button type="button" className="secondary" onClick={() => void copyEarlier()}>{t("quality.earlierCopy")} ({earlier.values})</button></RoleFence></div>}
          {rules.length > 0 && <details className="qc-enter" key={current ? "done" : "open"} open={!current}><summary>{t(current ? "quality.changeValues" : "quality.enterValues")}</summary><div className="qc-profile">
            <RoleFence quiet><table className="sl-table"><thead><tr><th>{t("assays.metric")}</th><th>{t("assays.rules")}</th><th>{t("quality.value")}</th></tr></thead><tbody>
              {rules.map(r => <tr key={r.metric}><td>{qcMetricName(r.metric, t)}</td><td>{r.direction === "RANGE" ? `${r.minimum} – ${r.maximum}` : `${r.direction === "MIN" ? "≥" : r.direction === "MAX" ? "≤" : "="} ${r.threshold}`}</td>
                <td><input inputMode="decimal" aria-label={qcMetricName(r.metric, t)} value={values[r.metric] ?? ""} placeholder={latest(r.metric) == null ? "" : String(latest(r.metric))} onChange={e => setValues(v => ({ ...v, [r.metric]: e.target.value }))} /></td></tr>)}
            </tbody></table></RoleFence>
            <label>{t("quality.source")}<input value={metricSource} onChange={e => setMetricSource(e.target.value)} placeholder="Picard HsMetrics 3.3" /></label>
            <label>{t("quality.reviewNote")}<input value={reviewNote} onChange={e => setReviewNote(e.target.value)} /></label>
            <button type="button" className="primary" onClick={() => void saveProfileValues()}>{t(Object.values(values).some(v => String(v ?? "").trim()) ? "quality.saveAndAssess" : "quality.checkGate")}</button>
            {message && <p className="form-message" role="status">{message}</p>}
          </div></details>}
          <details><summary>{t("quality.otherMetric")}</summary><RoleFence quiet><form className="qc-record" onSubmit={recordMetric}>
            <label>{t("assays.metric")}<input list="qc-metrics" required value={metricName} onChange={e => setMetricName(e.target.value)} placeholder="mean_target_coverage" /></label>
            <datalist id="qc-metrics">{(quality?.assay?.configuration?.rules ?? []).map((r: any) => <option key={r.metric} value={r.metric} />)}</datalist>
            <label>{t("quality.value")}<input required inputMode="decimal" value={metricValue} onChange={e => setMetricValue(e.target.value)} /></label>
            <label>{t("quality.source")}<input value={metricSource} onChange={e => setMetricSource(e.target.value)} placeholder="Picard HsMetrics 3.3" /></label>
            <button type="submit" className="secondary">{t("quality.recordMetric")}</button>
          </form></RoleFence></details>
        </section>
        <RoleFence quiet><section className="panel"><h3>{t("quality.coverageImport")}</h3>
          <p><small>{t("quality.coverageHelp")}</small></p>
          <label>{t("quality.minDepth")}<input inputMode="numeric" value={minDepth} onChange={e => setMinDepth(e.target.value)} /></label>
          <label>{t("quality.coverageFile")}<input type="file" accept=".tsv,.csv,.txt,.bed,.gz" onChange={e => void upload(e.target.files?.[0])} /></label>
        </section></RoleFence>
      </div>
      <section className="panel">
        <div className="panel-head"><h3>{t("quality.identity")}</h3>
          <RoleFence quiet><span className="identity-run"><label className="inline">{t("quality.maxTrioError")} <input style={{ width: 80 }} value={maxTrioError} onChange={e => setMaxTrioError(e.target.value)} placeholder="0.01" /></label>
            <label className="inline">{t("quality.maxHetOutlier")} <input style={{ width: 80 }} value={maxHetOutlier} onChange={e => setMaxHetOutlier(e.target.value)} placeholder="0.12" /></label>
            <label className="inline">{t("quality.maxHomAltLow")} <input style={{ width: 80 }} value={maxHomAltLow} onChange={e => setMaxHomAltLow(e.target.value)} placeholder="0.12" /></label>
            <button className="button" type="button" onClick={() => void runIdentity()}>{t("quality.runIdentity")}</button></span></RoleFence></div>
        <p><small>{t("quality.identityHelp")}</small></p>
        {identity?.sex_check?.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>{t("quality.sample")}</th><th>{t("quality.recordedSex")}</th><th>{t("quality.inferredSex")}</th><th>{t("quality.xSites")}</th><th>{t("quality.status")}</th></tr></thead>
          <tbody>{identity.sex_check.map((r: any) => <tr key={r.sample}><td>{r.sample}</td><td>{prettyLabel(r.recorded_sex ?? "—")}</td><td>{r.inferred_sex === "U" ? t("quality.sexNotKnown") : prettyLabel(r.inferred_sex)}</td><td>{r.x_sites}</td><td><span className={`badge ${badge(r.status)}`}>{prettyLabel(r.status)}</span></td></tr>)}</tbody></table></div> : <p>{t("quality.noIdentity")}</p>}
        {identity?.identity_matches?.map((r: any) => <p key={`id-${r.sample}`}>{t("quality.identityMatch")} ({r.sample}): <span className={`badge ${badge(r.status)}`}>{prettyLabel(r.status)}</span>{(r.matches ?? []).length ? <> — {t("quality.identityMatchWarn")} {(r.matches ?? []).map((m: any) => m.case_identifier).join(", ")}</> : r.status === "INSUFFICIENT_DATA" ? <> — {say(r.message ?? "")}</> : null}</p>)}
        {identity?.allele_balance?.map((r: any) => <p key={`ab-${r.sample}`}>{t("quality.alleleBalance")} ({r.sample}): {r["heterozygous_outside_0.3_0.7"] ?? "—"} / {r["homozygous_alt_below_0.9"] ?? "—"} <span className={`badge ${badge(r.status)}`}>{prettyLabel(r.status)}</span>{r.status === "WARN" ? <> — {t("quality.alleleBalanceWarn")}</> : null}</p>)}
        {identity?.homozygosity?.map((r: any) => <p key={`roh-${r.sample}`}>{t("quality.identical")} ({r.sample}): {say(r.message ?? "")}{r.regions?.length ? <><br /><small>{r.regions.slice(0, 12).map((g: any) => `chr${g.chromosome}:${(g.start / 1e6).toFixed(1)}–${(g.end / 1e6).toFixed(1)}`).join(" · ")}</small></> : null}</p>)}
        {identity?.trio_check && <p>{t("quality.trio")}: {identity.trio_check.child} / {identity.trio_check.father} / {identity.trio_check.mother} — {identity.trio_check.mendelian_errors} {t("quality.mendelianErrors")} ({identity.trio_check.error_rate ?? "—"}) <span className={`badge ${badge(identity.trio_check.status)}`}>{prettyLabel(identity.trio_check.status)}</span></p>}
        {identity?.trio_check?.status === "INCONSISTENT" && <p className="notice error-notice" role="alert">{t("triage.parentsDoNotFit")}</p>}
      </section>
      {gaps && <section className="panel">
        <div className="panel-head"><h3>{t("quality.coverageGaps")}</h3>
          <label className="inline">{t("quality.threshold")} <input style={{ width: 80 }} value={threshold} onChange={e => setThreshold(e.target.value)} onBlur={() => void load()} />%</label></div>
        <p>{gaps.panels.length ? gaps.panels.map(p => `${p.name} v${p.version}`).join(", ") : t("quality.noPanel")} · {gaps.genes_with_coverage}/{gaps.genes_in_scope} {t("quality.genesWithCoverage")}</p>
        {gaps.below_threshold.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>{t("triage.col.gene")}</th><th>% ≥ {t("quality.minDepth")}</th><th>{t("quality.meanDepth")}</th></tr></thead>
          <tbody>{gaps.below_threshold.map(g => <tr key={g.gene}><td><strong>{g.gene}</strong></td><td>{g.pct_bases_at_min_depth.toFixed(1)}% (≥{g.min_depth}x)</td><td>{g.mean_depth ?? "—"}</td></tr>)}</tbody></table></div> : gaps.genes_with_coverage === 0 ? <p><span className="badge active">{t("quality.noCoverageYet")}</span></p> : <p><span className="badge success">{t("quality.noGaps")}</span></p>}
        {gaps.not_reported.length > 0 && <p><strong>{t("quality.notReported")}:</strong> {gaps.not_reported.join(", ")}</p>}
        <small>{t("quality.reportNote")}</small>
      </section>}
    </section>
  );
}
