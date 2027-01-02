"use client";

import { RoleFence } from "../../../../components/role-fence";
import { refusalText } from "../../../../lib/server-text";
import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { getAccessToken } from "../../../../lib/auth-client";
import { apiJson } from "../../../../lib/api-client";
import { API_BASE } from "../../../../lib/api-base";
import { openAnalysis } from "../../../../lib/open-analysis";
import { useLanguage } from "../../../../lib/i18n";
import { scrollToPart } from "../../../../lib/scroll-to";
import { OpenReads } from "../../../../components/open-reads";
import { ReadSupport, type Support } from "../../../../components/read-support";
import { DiagnosisCandidates } from "../../../../components/diagnosis-candidates";

type TriageVariant = {
  variant_id: string; gene: string; chromosome: string; position: number; reference: string; alternate: string;
  consequence: string; protein_change: string; impact: string; zygosity: string; triage_frequency: number | null;
  triage_frequency_source: string | null; clinvar_significance: string; classification: string; tier: string; tier_reasons: string[]; read_support?: Support | null; parental_origin?: string; compound_heterozygous_phase?: string; parent_calls?: Partial<Record<"mother" | "father", { genotype: string | null; depth: number | null; quality: number | null }>>; phenotype_rank: number | null; phenotype_score: number | null; exomiser_combined_score: number | null; in_house_cases?: number; in_house_cases_total?: number;
};
type TriageResult = { family_genotypes?: boolean; family_results?: string; parentage_doubtful?: boolean; family_file_merged?: boolean; phenotype_prioritisation?: { exomiser_version?: string; genome_data_version?: string; phenotype_data_version?: string; phenotype_evidence?: string; hpo_terms?: { present: string[] } } | null; case_panels?: { name: string; version: string }[]; analysed_variants: number; no_call_variants?: number; tier_counts: Record<string, number>; basis: Record<string, string>; request: { frequency_threshold: number }; variants: TriageVariant[] };

const MODELS = ["ANY", "AUTOSOMAL_DOMINANT", "AUTOSOMAL_RECESSIVE", "X_LINKED"] as const;
const tierClass = (tier: string) => tier === "TIER_1" ? "danger" : tier === "TIER_2" ? "active" : "neutral";

export default function TriagePage() {
  const { label: pretty } = useLanguage();
  const { t, say } = useLanguage();
  const [analysisId, setAnalysisId] = useState("");
  const [model, setModel] = useState<string>("ANY");
  const [panel, setPanel] = useState("");
  const [maxAf, setMaxAf] = useState("");
  const [lowImpact, setLowImpact] = useState(false);
  const [result, setResult] = useState<TriageResult | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [ranking, setRanking] = useState(false);
  const [rankingVersion, setRankingVersion] = useState(0);

  useEffect(() => { openAnalysis().then(id => { setAnalysisId(id); if (!id) setMessage(t("triage.noAnalysis")); }).catch(e => setMessage(e instanceof Error ? e.message : String(e))); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const [shown, setShown] = useState(50);   // an exome has thousands: one endless page was slow to open and to scroll
  const results = useRef<HTMLElement>(null);
  const [asked, setAsked] = useState<string[]>([]);   // the genes of the list in use
  const latestRequest = useRef(0);
  const latestRun = useRef<(event?: FormEvent, keepMessage?: boolean) => Promise<void>>(async () => undefined);
  const gone = useRef(false);
  useEffect(() => { gone.current = false; return () => { gone.current = true; }; }, []);
  const run = async (event?: FormEvent, keepMessage = false) => {
    event?.preventDefault();
    if (maxAf.trim() && !(Number(maxAf) >= 0 && Number(maxAf) <= 1)) { setMessage(t("triage.frequencyRange")); return; }
    if (!analysisId) { setMessage(t("triage.noAnalysis")); return; }
    const request = ++latestRequest.current;
    setBusy(true); if (!keepMessage) setMessage("");
    try {
      const params = new URLSearchParams({ inheritance_model: model, panel_genes: panel.replace(/[\s;]+/g, ","), include_low_impact: String(lowImpact) });
      if (maxAf.trim()) params.set("max_frequency", maxAf.trim());
      const token = await getAccessToken();
      const response = await fetch(`${API_BASE}/analyses/${analysisId}/triage?${params}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
      const body = await response.json().catch(() => null);
      if (request !== latestRequest.current) return;   // a later question was asked; this answer belongs to the earlier filters
      if (!response.ok) throw new Error(refusalText(body, response.status));
      setResult(body); if (!keepMessage) setShown(50);
      setAsked(panel.toUpperCase().split(/[\s,;]+/).filter(Boolean));
      // The list stands below the ranking: without this the button seemed to do nothing.
      if (event) window.setTimeout(() => scrollToPart(results.current), 60);
    } catch (error) { if (request === latestRequest.current) setMessage(error instanceof Error ? error.message : t("triage.failed")); }
    finally { if (request === latestRequest.current) setBusy(false); }
  };
  latestRun.current = run;

  // The list opens with the laboratory's own defaults; the button applies changed filters.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (analysisId) void run(); }, [analysisId]);

  // Family results come a little after the analysis: read the list again until they are there.
  useEffect(() => {
    if (result?.family_results !== "PENDING") return;
    const timer = setTimeout(() => { setRankingVersion(v => v + 1); void run(undefined, true); }, 15000);
    return () => clearTimeout(timer);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [result]);

  const runExomiser = async () => {
    if (!analysisId) { setMessage(t("triage.noAnalysis")); return; }
    setMessage("");
    try {
      const token = await getAccessToken();
      const response = await fetch(`${API_BASE}/analyses/${analysisId}/phenotype-prioritisation`, { method: "POST", headers: token ? { Authorization: `Bearer ${token}` } : {} });
      const body = await response.json().catch(() => null);
      if (!response.ok) throw new Error(refusalText(body, response.status));
      setRanking(true); setMessage(t("triage.prioritisationQueued"));
      for (let i = 0; i < 720; i++) {
        await new Promise(r => setTimeout(r, 5000));
        if (gone.current) return;
        const latest = (await apiJson(`/analyses/${analysisId}/phenotype-prioritisation`)).run;
        if (latest?.status === "SUCCEEDED") { setMessage(t("triage.prioritisationDone")); setRankingVersion(v => v + 1); await latestRun.current(undefined, true); return; }   // with the filters of now, not of the start
        if (latest?.status === "FAILED") throw new Error(`${t("triage.prioritisationFailed")}: ${latest.error ?? ""}`);
      }
    } catch (error) { setMessage(error instanceof Error ? error.message : t("triage.failed")); }
    finally { setRanking(false); }
  };

  return (
    <section className="page-stack">
      <header className="page-header"><div className="section-kicker">{t("triage.kicker")}</div><h1>{t("triage.title")}</h1><p>{t("triage.lead")}</p></header>
      <form className="panel triage-filters" onSubmit={run}>
        <label>{t("triage.model")}<select value={model} onChange={e => setModel(e.target.value)}>{MODELS.map(m => <option key={m} value={m}>{t(`triage.model.${m}` as never)}</option>)}</select></label>
        <label>{t("triage.panelOverride")}<textarea rows={2} value={panel} onChange={e => setPanel(e.target.value)} placeholder="SCN1A, SCN2A, KCNQ2" /></label>
        <label>{t("triage.maxAf")}<input inputMode="decimal" value={maxAf} onChange={e => setMaxAf(e.target.value)} placeholder={t("triage.maxAfDefault")} /></label>
        <label className="inline"><input type="checkbox" checked={lowImpact} onChange={e => setLowImpact(e.target.checked)} />{t("triage.lowImpact")}</label>
        <div className="form-actions"><button className="button" disabled={busy}>{busy ? t("auth.working") : t("triage.run")}</button>
        <RoleFence quiet><button className="button secondary" type="button" disabled={ranking} onClick={() => void runExomiser()}>{ranking ? t("triage.prioritisationRunning") : t("triage.runPrioritisation")}</button></RoleFence></div>
        {message && <p className="form-message" role="status">{message}</p>}
      </form>
      <DiagnosisCandidates analysisId={analysisId} version={rankingVersion} />
      {result && <section className="panel" ref={results}>
        <div className="panel-head"><h3>{result.variants.length} {t("triage.candidates")} · {result.analysed_variants} {t("triage.analysed")}</h3>
          <div className="queue-badges">{["TIER_1", "TIER_2", "TIER_3", "UNTIERED"].map(tier => <span key={tier} className={`badge ${tierClass(tier)}`}>{pretty(tier)}: {result.tier_counts[tier] ?? 0}</span>)}</div></div>
        {result.phenotype_prioritisation ? <p><strong>{t("triage.prioritisation")}:</strong> Exomiser {result.phenotype_prioritisation.exomiser_version} · {t("triage.dataVersion")} {result.phenotype_prioritisation.genome_data_version}/{result.phenotype_prioritisation.phenotype_data_version}{result.phenotype_prioritisation.phenotype_evidence ? ` · ${t(result.phenotype_prioritisation.phenotype_evidence === "HUMAN_ONLY" ? "policies.rankingHuman" : "policies.rankingAll")}` : ""} · HPO {result.phenotype_prioritisation.hpo_terms?.present?.join(", ")}</p> : <p><small>{t("triage.noPrioritisation")}</small></p>}{result.case_panels?.length ? <p><strong>{t("nav.panels")}:</strong> {result.case_panels.map(p => `${p.name} v${p.version}`).join(", ")}</p> : null}<small>{t("triage.basis")}: {say(result.basis.impact)} · {say(result.basis.tiering)} · {say(result.basis.frequency)} ({t("triage.threshold")} {result.request.frequency_threshold})</small>
        {asked.length > 0 && <p className="notice">{t("triage.listFirst")}{asked.some(g => !result.variants.some(v => String(v.gene ?? "").toUpperCase() === g)) && <> {t("triage.listWithout")} <bdi>{asked.filter(g => !result.variants.some(v => String(v.gene ?? "").toUpperCase() === g)).join(", ")}</bdi></>}</p>}
        {Boolean(result.no_call_variants) && <p className="quiet">{result.no_call_variants} {t("triage.noCall")}</p>}
        {result.family_results === "PENDING" && <p className="notice" role="alert">{t("triage.familyPending")}</p>}
        {result.family_results === "FAILED" && <p className="notice error-notice" role="alert">{t("triage.familyFailed")} <Link href="/app/pedigree">{t("triage.openFamily")}</Link></p>}
        {result.parentage_doubtful && <p className="notice error-notice" role="alert">{t("triage.parentsDoNotFit")}</p>}
        {result.family_file_merged && <p className="notice" role="alert">{t("pedigree.genotypesMerged")}</p>}
        <div className="table-scroll"><table className="data-table triage-table">
          <thead><tr><th>{t("triage.col.gene")}</th><th>{t("triage.col.variant")}</th><th>{t("triage.col.consequence")}</th><th>{t("triage.col.reasons")}</th><th>{t("triage.col.zygosity")}</th>{result.family_genotypes && <th>{t("triage.col.origin")}</th>}<th>{t("triage.col.phenotype")}</th><th>{t("triage.col.frequency")}</th><th>{t("triage.col.classification")}</th></tr></thead>
          <tbody>{result.variants.slice(0, shown).map(v => <tr key={v.variant_id}>
            <td><strong>{v.gene || "—"}</strong><br /><span className={`badge ${tierClass(v.tier)}`}>{pretty(v.tier)}</span></td>
            <td>{v.chromosome}:{v.position} {v.reference}&gt;{v.alternate}<br /><small>{v.protein_change || ""}</small><br /><Link className="text-button" href={`/app/review?variant=${v.variant_id}`}>{t("triage.curate")}</Link> <OpenReads analysisId={analysisId} variantId={v.variant_id} /></td>
            <td>{String(v.consequence ?? "").split(",").map(c => pretty(c.trim())).join(", ")}<br /><small>{pretty(v.impact)}</small></td>
            <td className="triage-why"><small>{v.tier_reasons.map(r => say(r)).join(" · ")}</small></td>
            <td>{pretty(v.zygosity)}<br /><ReadSupport support={v.read_support} /></td>
            {result.family_genotypes && <td><strong>{v.parental_origin ? t(`triage.origin.${v.parental_origin}` as never) : "—"}</strong>
              {v.compound_heterozygous_phase === "IN_TRANS" && <>{" "}<span className="badge active">{t("triage.inTrans")}</span></>}
              {(["mother", "father"] as const).map(who => v.parent_calls?.[who] && <small key={who} style={{ display: "block" }}>{t(`triage.${who}` as never)} {v.parent_calls[who]!.genotype ?? "—"}{v.parent_calls[who]!.depth == null ? "" : ` · DP ${v.parent_calls[who]!.depth}`}{v.parent_calls[who]!.quality == null ? "" : ` · GQ ${v.parent_calls[who]!.quality}`}</small>)}</td>}
            <td>{v.phenotype_rank == null ? "—" : `#${v.phenotype_rank}`}<br /><small>{v.exomiser_combined_score == null ? "" : `${t("triage.combined")} ${v.exomiser_combined_score.toFixed(3)} · ${t("triage.phenotypeScore")} ${v.phenotype_score?.toFixed(3) ?? "—"}`}</small></td>
            <td>{v.triage_frequency == null ? "—" : v.triage_frequency === 0 ? "0" : v.triage_frequency.toExponential(2)}<br /><small>{v.triage_frequency_source ?? ""}</small><br /><small>{t("triage.col.inHouse")}: {v.in_house_cases == null ? "—" : `${v.in_house_cases} / ${v.in_house_cases_total}`}</small></td>
            <td>{pretty(v.classification)}<br /><small>{t("triage.col.clinvar")}: {say(pretty(v.clinvar_significance)) || "—"}</small></td>
          </tr>)}</tbody>
        </table></div>
        {result.variants.length > shown && <div className="actions-row"><button type="button" className="secondary" onClick={() => setShown(n => n + 50)}>{t("triage.showMore")}</button>
          <span className="quiet">{shown} / {result.variants.length}</span></div>}
      </section>}
    </section>
  );
}
