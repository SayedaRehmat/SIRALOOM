"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { uiLocale } from "../lib/locale";

export type EarlierDecision = { classification: string; case_identifier: string; analysis_id: string; approved_at: string | null; same_case?: boolean;
  specification_id?: string; specification_version?: string; criteria?: Array<{ criterion: string; strength: string; reason?: string | null }>;
  reported?: { condition?: string; condition_id?: string; condition_inheritance?: string; interpretation?: string; recommendation?: string } };

/** What this laboratory already signed for the same variant, so a reanalysis or a second patient does not start from zero. */
export function EarlierDecisions({ analysisId, variantId, onUse }: { analysisId: string; variantId: string; onUse?: (d: EarlierDecision) => void }) {
  const { t, label } = useLanguage();
  const [data, setData] = useState<{ lab_case_count: number; lab_prior_classifications: EarlierDecision[] } | null>(null);
  const [used, setUsed] = useState("");
  useEffect(() => {
    let live = true;
    setData(null); setUsed("");
    apiJson(`/analyses/${analysisId}/variants/${variantId}/lab-history`).then(d => { if (live) setData(d); }).catch(() => undefined);
    return () => { live = false; };
  }, [analysisId, variantId]);
  if (!data || (!data.lab_prior_classifications.length && !data.lab_case_count)) return null;
  // The same decision signed again for the same case (a revised report) is shown once, newest first.
  const same = (d: EarlierDecision) => JSON.stringify([d.case_identifier, d.classification, d.reported?.condition, (d.criteria ?? []).map(c => c.criterion + c.strength).sort()]);
  const decisions = data.lab_prior_classifications.filter((d, i, all) => all.findIndex(x => same(x) === same(d)) === i);
  return (
    <section className="clinical-card earlier-decisions">
      <h4>{t("review.earlierTitle")}</h4>
      {data.lab_case_count > 0 && <p className="quiet">{t("review.earlierCases")}: {data.lab_case_count}</p>}
      {decisions.map(d => (
        <div className="context-row" key={d.analysis_id}>
          <span><bdi>{d.case_identifier}</bdi>{d.same_case ? ` · ${t("review.earlierSameCase")}` : ""}{d.approved_at ? ` · ${new Date(d.approved_at).toLocaleDateString(uiLocale())}` : ""}</span>
          <strong>{label(d.classification)}{d.reported?.condition ? ` · ${d.reported.condition}` : ""}</strong>
          {!!d.criteria?.length && <small>{d.criteria.map(c => `${c.criterion} ${label(c.strength)}`).join(" · ")}</small>}
          {onUse && <button className="ghost" onClick={() => { onUse(d); setUsed(d.analysis_id); }}>{t("review.earlierUse")}</button>}
          {used === d.analysis_id && <small role="status" className="ok-text">{t("review.earlierUsed")}</small>}
        </div>))}
    </section>
  );
}
