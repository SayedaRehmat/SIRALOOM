"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Item = { variant_id: string; gene: string | null; chromosome: string; position: number; reference: string; alternate: string;
  suggested_class: string | null; criteria: Array<{ criterion: string; strength: string }> };

/** Variants with evidence but no class yet, strongest first. The class shown is a suggestion and is never stored. */
export function AwaitingDecision({ analysisId, selected }: { analysisId: string; selected?: string }) {
  const { t, label } = useLanguage();
  const [data, setData] = useState<{ total: number; items: Item[] } | null>(null);
  useEffect(() => {
    let current = true;
    setData(null);
    if (analysisId) apiJson(`/analyses/${analysisId}/review-queue/awaiting`).then(d => { if (current) setData(d); }).catch(() => undefined);
    return () => { current = false; };
  }, [analysisId]);
  if (!data?.items.length) return null;
  return (
    <section className="awaiting-decision">
      <h3>{t("review.awaiting")} · {data.total}</h3>
      <p className="quiet">{t("review.awaitingHelp")}</p>
      <div className="queue-list">{data.items.map(i => (
        <a className={`queue-item ${selected === i.variant_id ? "selected" : ""}`} key={i.variant_id} href={`/app/review?variant=${i.variant_id}`}>
          <div className="queue-main"><strong>{i.gene ?? "—"} · {i.chromosome}:{i.position} {i.reference} → {i.alternate}</strong></div>
          <div className="queue-badges"><span className="badge neutral">{t("review.suggested")}: {i.suggested_class ? label(i.suggested_class) : t("review.suggestedNone")}</span></div>
          <div className="queue-meta">{i.criteria.map(c => <span key={c.criterion}>{c.criterion} {label(c.strength)}</span>)}</div>
        </a>))}</div>
      {data.total > data.items.length && <p className="quiet">{t("review.awaitingMore")}</p>}
    </section>
  );
}
