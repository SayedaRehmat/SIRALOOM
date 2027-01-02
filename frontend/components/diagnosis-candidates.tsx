"use client";

import { ReadSupport, type Support } from "./read-support";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { useAnalysisFinished } from "../lib/analysis-state";

type Candidate = {
  gene: string; exomiser_rank: number | null; exomiser_combined_score: number | null; fitting_models: string[];
  best_classification: string | null; best_tier: string; reasons: string[];
  variants: Array<{ variant_id: string; chromosome: string; position: number; reference: string; alternate: string; protein_change?: string; zygosity?: string; parental_origin?: string; read_support?: Support | null; check_first?: string[] | null }>;
};

/** Exomiser's order, unchanged, with the facts of the case under each gene. Genes without an Exomiser rank stand in their own group. */
export function DiagnosisCandidates({ analysisId, version = 0 }: { analysisId: string; version?: number }) {
  const { t, label, say } = useLanguage();
  const [rows, setRows] = useState<Candidate[] | null>(null);
  const finished = useAnalysisFinished();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const turn = useRef(0);
  const load = useCallback(async () => {
    const mine = ++turn.current;
    if (!analysisId) return;
    setBusy(true); setMessage("");
    try { const found = (await apiJson(`/analyses/${analysisId}/diagnosis-candidates`)).candidates ?? []; if (mine === turn.current) setRows(found); }
    catch (e) { if (mine === turn.current) setMessage(e instanceof Error ? e.message : String(e)); }
    finally { if (mine === turn.current) setBusy(false); }
  }, [analysisId]);
  useEffect(() => { setRows(null); }, [analysisId]);   // never the genes of another analysis
  // A new version means that a new Exomiser result exists: the list must not keep the old ranks.
  useEffect(() => { void load(); }, [load, version]);
  const ranked = (rows ?? []).filter(c => c.exomiser_rank != null);
  const groups = [["candidates.ranked", ranked], [ranked.length ? "candidates.notRanked" : "candidates.noExomiser", (rows ?? []).filter(c => c.exomiser_rank == null)]] as const;
  return (
    <section className="panel">
      <div className="panel-head"><div><h3>{t("candidates.title")}</h3><p className="muted">{t("candidates.intro")}</p></div>
        <button className="button secondary" type="button" disabled={busy} onClick={() => void load()}>{busy ? t("auth.working") : t("candidates.run")}</button></div>
      {message && <p className="form-message" role="status">{message}</p>}
      {rows && !rows.length && <p className="muted">{t(finished === false ? "caseTabs.listNotReady" : "candidates.none")}</p>}
      {rows && rows.length > 0 && groups.map(([title, group]) => group.length > 0 && <div key={title}>
        <h4 className="settings-subhead">{t(title)}</h4>
        <ol className="candidate-list">{group.map(c => (
          <li key={c.gene}>
            <div className="candidate-head"><strong>{c.exomiser_rank == null ? "" : `#${c.exomiser_rank} `}{c.gene}</strong>
              {c.exomiser_rank != null && <small className="muted">{t("candidates.exomiserScore")} {c.exomiser_combined_score?.toFixed(3) ?? "—"}</small>}</div>
            <ul>{c.reasons.map(r => <li key={r}>{say(r)}</li>)}</ul>
            <small>{c.variants.map(v => (
              <span key={v.variant_id}><Link className="text-button" href={`/app/review?variant=${v.variant_id}`}>
                {v.chromosome}:{v.position} {v.reference}&gt;{v.alternate}{v.protein_change ? ` (${v.protein_change})` : ""}
              </Link>{v.zygosity ? ` · ${label(v.zygosity)}` : ""}{v.parental_origin ? ` · ${t(`triage.origin.${v.parental_origin}` as never)}` : ""}
                {v.read_support && <>{" · "}<ReadSupport support={v.read_support} /></>}
                {v.check_first?.map(n => <span key={n} className="candidate-check">⚠ {say(n)}</span>)}<br /></span>))}</small>
          </li>
        ))}</ol></div>)}
    </section>
  );
}
