"use client";

import { useLanguage } from "../lib/i18n";

type Criterion = { criterion: string; strength: string };
export type NextClass = { now?: string; changes?: { criteria: Criterion[]; class: string }[]; new_in_the_child?: string | null; points_missing?: number | null; points_class?: string | null };
export type ClinvarOpinion = { side: string; class: string; review_status: string; differs: boolean } | null | undefined;

/** One harmful copy of a recessive gene: where the second fault could hide. */
export function SecondFault({ notes }: { notes?: string[] }) {
  const { t, say } = useLanguage();
  if (!notes?.length) return null;
  return <div className="notice todo" role="alert"><strong>{t("review.secondFault")}</strong>{notes.map(n => <span key={n}>{say(n)}</span>)}</div>;
}

/** What would change the class, calculated with the same rules as the class itself. */
export function NextClassHints({ next }: { next?: NextClass }) {
  const { t, label } = useLanguage();
  if (!next || !(next.changes?.length || next.new_in_the_child || next.points_missing)) return null;
  const names = (c: Criterion[]) => c.map(x => `${x.criterion} (${label(x.strength)})`).join(" + ");
  return (
    <section className="points-summary criterion-suggestions" aria-label={t("review.nextTitle")}>
      <div className="points-head"><strong>{t("review.nextTitle")}</strong></div>
      <ul>
        {!!next.points_missing && next.points_class && <li>{t("review.nextPoints").replace("{n}", String(next.points_missing)).replace("{c}", label(next.points_class))}</li>}
        {(next.changes ?? []).map(c => <li key={names(c.criteria)}>{t("review.nextAccept").replace("{k}", names(c.criteria)).replace("{c}", label(c.class))}</li>)}
        {next.new_in_the_child && <li>{t("review.nextParents").replace("{c}", label(next.new_in_the_child))}</li>}
      </ul>
      <small>{t("review.nextHelp")}</small>
    </section>
  );
}

/** The class differs from what several laboratories or an expert panel say. */
export function ClinvarDiffers({ opinion, result }: { opinion: ClinvarOpinion; result?: string }) {
  const { t, say, label } = useLanguage();
  if (!opinion?.differs || !result) return null;
  return <p className="notice todo" role="alert">{t("review.clinvarDiffers").replace("{a}", opinion.class.split("/").map(label).join(" / ")).replace("{s}", say(opinion.review_status)).replace("{b}", label(result))}</p>;
}
