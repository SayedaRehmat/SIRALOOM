"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { useLive } from "../lib/live";

type Summary = {
  target_days: number; stages: Record<string, number>; open_total: number; overdue: number;
  open_cases: Array<{ case_id: string; case_identifier: string; stage: string; age_days: number; overdue: boolean; waiting_for?: string | null; analysis_id: string | null }>;
  turnaround_90_days: { signed_cases: number; median_days: number | null; p90_days: number | null; within_target_pct: number | null };
};
const STAGES = ["NO_ANALYSIS", "ANALYSING", "NEEDS_ATTENTION", "IN_REVIEW", "AWAITING_SIGN_OUT", "SIGNED"];

/** Where every case is, the oldest open cases, and turnaround against the laboratory's target. */
export function WorkSummary() {
  const { t } = useLanguage();
  const [target, setTarget] = useState(14);
  const [data, setData] = useState<Summary | null>(null);
  const [error, setError] = useState("");
  const read = () => apiJson(`/system/work-summary?target_days=${target}`).then(d => { setData(d); setError(""); }).catch(e => setError(e instanceof Error ? e.message : String(e)));
  useEffect(() => { void read(); }, [target]);
  useLive(read, 20);
  if (error) return <div className="notice error-notice" role="status">{t("work.unavailable")}: {error}</div>;
  if (!data) return null;
  const tat = data.turnaround_90_days;
  return (
    <section className="panel work-summary">
      <div className="panel-head"><h3>{t("work.title")}</h3>
        <label className="inline">{t("work.target")}<input type="number" min={1} max={365} value={target} onChange={e => setTarget(Number(e.target.value) || 14)} style={{ width: 70 }} /></label></div>
      <div className="operations-metrics">
        {STAGES.map(s => <article key={s}><span>{t(`work.stage.${s}` as never)}</span><strong>{data.stages[s] ?? 0}</strong></article>)}
      </div>
      <p className="quiet">{tat.signed_cases > 0 && <>{t("work.tat").replace("{n}", String(tat.signed_cases)).replace("{median}", tat.median_days == null ? "—" : String(tat.median_days))
        .replace("{p90}", tat.p90_days == null ? "—" : String(tat.p90_days)).replace("{within}", tat.within_target_pct == null ? "—" : String(tat.within_target_pct))}
        {" · "}</>}<strong>{data.overdue}</strong> {t("work.overdue")}</p>
      {data.open_cases.length > 0 && <table className="sl-table">
        <thead><tr><th>{t("work.case")}</th><th>{t("work.stage")}</th><th>{t("work.age")}</th></tr></thead>
        <tbody>{data.open_cases.slice(0, 15).map(c => (
          <tr key={c.case_id} className={c.overdue ? "overdue-row" : ""}>
            <td><Link href={`/app/cases/${c.case_id}`}>{c.case_identifier}</Link></td>
            <td>{c.waiting_for === "DIRECTOR_ACCEPTANCE" ? t("work.waitingDirector") : t(`work.stage.${c.stage}` as never)}</td>
            <td>{c.age_days} {t("work.days")}{c.overdue ? ` · ${t("work.overdueOne")}` : ""}</td>
          </tr>))}</tbody>
      </table>}
    </section>
  );
}
