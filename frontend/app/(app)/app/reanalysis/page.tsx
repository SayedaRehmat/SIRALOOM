"use client";

import { useEffect, useState } from "react";
import { apiJson, prettyLabel } from "../../../../lib/api-client";
import { useLanguage } from "../../../../lib/i18n";
import { uiLocale } from "../../../../lib/locale";

type Candidate = { candidate_id: string; case_id: string; parent_analysis_id: string; child_analysis_id: string | null; trigger_type: string; earliest_affected_step: string; reason: string; status: string; child_analysis_status: string | null; created_at: string };

export default function ReanalysisInbox() {
  const { t, say } = useLanguage();
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [message, setMessage] = useState("");
  const load = async () => {
    try { const body = await apiJson("/reanalysis/candidates"); setCandidates(Array.isArray(body) ? body : body.items ?? body.candidates ?? []); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  useEffect(() => { void load(); }, []);
  const execute = async (id: string) => {
    setMessage("");
    try { await apiJson(`/reanalysis/candidates/${id}/execute`, { method: "POST" }); setMessage(t("reanalysis.started")); await load(); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  return (
    <section className="page-stack">
      <header className="page-header"><div className="section-kicker">{t("reanalysis.kicker")}</div><h1>{t("reanalysis.title")}</h1><p>{t("reanalysis.lead")}</p></header>
      {message && <p className="form-message" role="status">{message}</p>}
      <section className="panel">
        {candidates.length ? <div className="table-scroll"><table className="data-table">
          <thead><tr><th>{t("reanalysis.trigger")}</th><th>{t("reanalysis.reason")}</th><th>{t("reanalysis.fromStep")}</th><th>{t("reanalysis.status")}</th><th>{t("reanalysis.created")}</th><th /></tr></thead>
          <tbody>{candidates.map(c => <tr key={c.candidate_id}>
            <td><span className="badge neutral">{prettyLabel(c.trigger_type)}</span></td><td>{say(c.reason)}</td><td>{prettyLabel(c.earliest_affected_step)}</td>
            <td>{prettyLabel(c.status)}{c.child_analysis_status ? <><br /><small>{prettyLabel(c.child_analysis_status)}</small></> : null}</td>
            <td><small>{new Date(c.created_at).toLocaleString(uiLocale())}</small></td>
            <td>{["PENDING", "STARTED"].includes(c.status) && !c.child_analysis_id ? <button className="text-button" onClick={() => void execute(c.candidate_id)}>{t("reanalysis.execute")}</button> : null}</td>
          </tr>)}</tbody></table></div> : <p>{t("reanalysis.none")}</p>}
      </section>
    </section>
  );
}
