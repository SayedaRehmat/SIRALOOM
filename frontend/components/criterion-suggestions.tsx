"use client";

import { useLanguage } from "../lib/i18n";

export type CriterionSuggestion = { criterion: string; strength: string | null; reason: string; check: string[]; evidence_ids: string[] };

/** What the family and the case already say about criteria that a person decides. Nothing counts before the reviewer accepts it. */
export function CriterionSuggestions({ items, filled, onUse }: { items: CriterionSuggestion[]; filled: string; onUse?: (s: CriterionSuggestion) => void }) {
  const { t, label, say } = useLanguage();
  if (!items.length) return null;
  return (
    <section className="points-summary criterion-suggestions" aria-label={t("review.suggestTitle")}>
      <div className="points-head"><strong>{t("review.suggestTitle")}</strong></div>
      <small>{t("review.suggestHelp")}</small>
      {items.map(s => (
        <div className="criterion-suggestion" key={s.criterion + s.reason}>
          <div className="criterion-head"><strong>{s.criterion}</strong><span className="badge neutral">{s.strength ? label(s.strength) : t("review.suggestNoStrength")}</span></div>
          <p>{say(s.reason)}</p>
          {s.check.length > 0 && <><b>{t("review.suggestCheck")}</b><ul>{s.check.map(c => <li key={c}>{say(c)}</li>)}</ul></>}
          {onUse && <div className="mini-actions"><button type="button" className="ghost" onClick={() => onUse(s)}>{t("review.suggestUse").replace("{c}", s.criterion)}</button></div>}
          {filled === s.criterion && <small role="status" className="ok-text">{t("review.suggestFilled").replace("{c}", s.criterion)}</small>}
        </div>))}
    </section>
  );
}
