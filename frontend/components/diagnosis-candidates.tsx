"use client";

import { ReadSupport, type Support } from "./read-support";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { useAnalysisFinished } from "../lib/analysis-state";

type Candidate = {
  rank: number; gene: string; score: number; components: Record<string, number>; fitting_models: string[];
  best_classification: string | null; best_tier: string; reasons: string[];
  variants: Array<{ variant_id: string; chromosome: string; position: number; reference: string; alternate: string; protein_change?: string; zygosity?: string; parental_origin?: string; read_support?: Support | null; check_first?: string[] | null }>;
};

/** Genes ranked across dominant, recessive and X-linked inheritance, with each point of the score explained. */
export function DiagnosisCandidates({ analysisId, version = 0 }: { analysisId: string; version?: number }) {
  const { t, label, say } = useLanguage();
  const [rows, setRows] = useState<Candidate[] | null>(null);
  const finished = useAnalysisFinished();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    if (!analysisId) return;
    setBusy(true); setMessage("");
    try { setRows((await apiJson(`/analyses/${analysisId}/diagnosis-candidates`)).candidates ?? []); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  }, [analysisId]);
  // A new version means that a new Exomiser result exists: the list must not keep the old ranks.
  useEffect(() => { void load(); }, [load, version]);
  return (
    <section className="panel">
      <div className="panel-head"><div><h3>{t("candidates.title")}</h3><p className="muted">{t("candidates.intro")}</p></div>
        <button className="button secondary" type="button" disabled={busy} onClick={() => void load()}>{busy ? t("auth.working") : t("candidates.run")}</button></div>
      {message && <p className="form-message" role="status">{message}</p>}
      {rows && !rows.length && <p className="muted">{t(finished === false ? "caseTabs.listNotReady" : "candidates.none")}</p>}
      {rows && rows.length > 0 && <ol className="candidate-list">
        {rows.map(c => (
          <li key={c.gene}>
            <div className="candidate-head"><strong>#{c.rank} {c.gene}</strong>
              <span className="badge active">{t("candidates.score")} {c.score}</span>
              <small className="muted">{Object.entries(c.components).map(([k, v]) => `${t(`candidates.part.${k}` as never)} ${v}`).join(" · ")}</small></div>
            <ul>{c.reasons.map(r => <li key={r}>{say(r)}</li>)}</ul>
            <small>{c.variants.map(v => (
              <span key={v.variant_id}><Link className="text-button" href={`/app/review?variant=${v.variant_id}`}>
                {v.chromosome}:{v.position} {v.reference}&gt;{v.alternate}{v.protein_change ? ` (${v.protein_change})` : ""}
              </Link>{v.zygosity ? ` · ${label(v.zygosity)}` : ""}{v.parental_origin ? ` · ${t(`triage.origin.${v.parental_origin}` as never)}` : ""}
                {v.read_support && <>{" · "}<ReadSupport support={v.read_support} /></>}
                {v.check_first?.map(n => <span key={n} className="candidate-check">⚠ {say(n)}</span>)}<br /></span>))}</small>
          </li>
        ))}
      </ol>}
    </section>
  );
}
