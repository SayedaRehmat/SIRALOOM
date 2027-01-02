"use client";

import { REVIEW_ROLES } from "../../../../lib/my-role";
import { RoleFence } from "../../../../components/role-fence";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiJson, prettyLabel } from "../../../../lib/api-client";
import { useLanguage } from "../../../../lib/i18n";
import { useLive } from "../../../../lib/live";
import { uiLocale } from "../../../../lib/locale";
import type { TranslationKey } from "../../../../lib/messages";

type Candidate = { candidate_id: string; case_id: string; case_identifier: string; analysis_version: number; parent_analysis_id: string; child_analysis_id: string | null; included_in_version?: number | null; trigger_type: string; earliest_affected_step: string; reason: string; changed_variants?: number | null; changes?: Change[] | null; status: string; child_analysis_status: string | null; created_at: string };

type Change = { variant_id: string | null; gene: string | null; coding_change: string | null; change: string; name?: string | null; old?: string | null; new?: string | null };

/** One change in words: what, before, now. */
function ChangeLine({ c }: { c: Change }) {
  const { t, label } = useLanguage();
  const word = (v?: string | null) => !v ? "—" : c.change === "EFFECT" ? v.split(/[,&]/).map(x => label(x.trim())).join(", ") : ["GENE_DISEASE", "LAB_CLASS"].includes(c.change) ? label(v) : v;
  return <div><strong><bdi>{[c.gene, c.coding_change].filter(Boolean).join(" ")}</bdi></strong>{c.gene ? " · " : ""}{t(`reanalysis.change.${c.change}` as TranslationKey)}{c.name ? <>: <bdi>{c.name}</bdi></> : null}
    {(c.old || c.new) && <> · <bdi>{c.change === "FINDING_FITS" ? c.new : <>{word(c.old)} → {word(c.new)}</>}</bdi></>}</div>;
}

export default function ReanalysisInbox() {
  const { t, say } = useLanguage();
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [message, setMessage] = useState("");
  const [declining, setDeclining] = useState("");
  const [reason, setReason] = useState("");
  const [starting, setStarting] = useState(false);
  const [total, setTotal] = useState(0);
  const [waitingTotal, setWaitingTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState(100);
  const [compared, setCompared] = useState({ compared: 0, changed: 0 });
  const [onlyChanged, setOnlyChanged] = useState(false);
  const load = async (count = shown, text = search, only = onlyChanged) => {
    try {
      const pages = [];
      // The server gives at most 500 at once.
      for (let offset = 0; offset < count; offset += 500) pages.push(await apiJson(`/reanalysis/candidates?page=true&offset=${offset}&limit=${Math.min(500, count - offset)}&changed=${only}&case=${encodeURIComponent(text)}`));
      setCandidates(pages.flatMap(p => p.items ?? [])); setTotal(pages[0]?.total ?? 0); setWaitingTotal(pages[0]?.waiting ?? 0); setCompared({ compared: pages[0]?.waiting_compared ?? 0, changed: pages[0]?.waiting_changed ?? 0 }); setShown(count);
    }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  useEffect(() => { void load(); }, []);
  useLive(() => load(), 20);
  const execute = async (id: string) => {
    setMessage(t("reanalysis.starting")); setStarting(true);
    try { await apiJson(`/reanalysis/candidates/${id}/execute`, { method: "POST" }); setMessage(t("reanalysis.started")); await load(); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setStarting(false); }
  };
  const decline = async (id: string) => {
    setMessage("");
    try { await apiJson(`/reanalysis/candidates/${id}/dismiss`, { method: "POST", body: JSON.stringify({ reason: reason.trim() }) }); setDeclining(""); setReason(""); setMessage(t("reanalysis.declined")); await load(); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };
  const waiting = (c: Candidate) => c.status === "PENDING" && !c.child_analysis_id;
  return (
    <section className="page-stack">
      <header className="page-header"><div className="section-kicker">{t("reanalysis.kicker")}</div><h1>{t("reanalysis.title")}</h1><p>{t("reanalysis.lead")}</p></header>
      {message && <p className="form-message" role="status">{message}</p>}
      <section className="panel">
        <form className="compact-form" onSubmit={e => { e.preventDefault(); void load(100, search); }}>
          <label>{t("reanalysis.search")}<input value={search} onChange={e => setSearch(e.target.value)} /></label> <button className="secondary" type="submit">{t("reanalysis.searchButton")}</button>
        </form>
        <p><strong>{waitingTotal}</strong> {t("reanalysis.waitingCount")} · {candidates.length} / {total} {t("reanalysis.shownCount")}</p>
        {compared.compared > 0 && <div className="notice todo" role="note">
          <strong>{t("reanalysis.changedOf").replace("{n}", String(compared.changed)).replace("{m}", String(compared.compared))}</strong>
          <span>{t("reanalysis.changedHelp")}</span>
          <label style={{ display: "flex", alignItems: "center", gap: 8 }}><input type="checkbox" style={{ width: "auto", margin: 0 }} checked={onlyChanged} onChange={e => { setOnlyChanged(e.target.checked); void load(100, search, e.target.checked); }} /> {t("reanalysis.onlyChanged")}</label>
        </div>}
        {candidates.length ? <div className="table-scroll"><table className="data-table">
          <thead><tr><th>{t("reanalysis.case")}</th><th>{t("reanalysis.trigger")}</th><th>{t("reanalysis.reason")}</th><th>{t("reanalysis.fromStep")}</th><th>{t("reanalysis.status")}</th><th>{t("reanalysis.created")}</th><th /></tr></thead>
          <tbody>{candidates.map(c => <tr key={c.candidate_id}>
            <td><Link href={`/app/cases/${c.case_id}`}><strong>{c.case_identifier}</strong></Link><br /><small>{t("reanalysis.analysis")} {c.analysis_version}</small></td>
            <td><span className="badge neutral">{prettyLabel(c.trigger_type)}</span></td><td>{say(c.reason)}
              {c.changed_variants === 0 && <><br /><small>{t("reanalysis.noneChanged")}</small></>}
              {(c.changes ?? []).slice(0, 5).map((v, i) => <ChangeLine key={i} c={v} />)}
              {(c.changes?.length ?? 0) > 5 && <details><summary>{t("reanalysis.moreChanges").replace("{n}", String(c.changes!.length - 5))}</summary>{c.changes!.slice(5).map((v, i) => <ChangeLine key={i} c={v} />)}</details>}</td><td>{prettyLabel(c.earliest_affected_step)}</td>
            <td>{prettyLabel(c.status)}{c.child_analysis_status ? <><br /><small>{prettyLabel(c.child_analysis_status)}</small></> : null}</td>
            <td><small>{new Date(c.created_at).toLocaleString(uiLocale())}</small></td>
            <td>{c.included_in_version ? <small>{t("reanalysis.included").replace("{n}", String(c.included_in_version))}</small> : ["PENDING", "STARTED"].includes(c.status) && (!c.child_analysis_id || /^(CREATED|CANCELL)/.test(c.child_analysis_status ?? "")) ? <RoleFence quiet><button className="secondary" disabled={starting} onClick={() => void execute(c.candidate_id)}>{t("reanalysis.execute")}</button></RoleFence> : null}
              {waiting(c) && !c.included_in_version && declining !== c.candidate_id ? <RoleFence roles={REVIEW_ROLES} quiet><button className="text-button" onClick={() => { setDeclining(c.candidate_id); setReason(""); }}>{t("reanalysis.notNeeded")}</button></RoleFence> : null}
              {declining === c.candidate_id && <form className="compact-form" onSubmit={e => { e.preventDefault(); void decline(c.candidate_id); }}>
                <label>{t("reanalysis.notNeededReason")}<input value={reason} minLength={10} required onChange={e => setReason(e.target.value)} /></label>
                <button className="secondary" type="submit">{t("reanalysis.confirmNotNeeded")}</button> <button className="text-button" type="button" onClick={() => setDeclining("")}>{t("reanalysis.cancel")}</button>
              </form>}</td>
          </tr>)}</tbody></table></div> : <p>{t("reanalysis.none")}</p>}
        {candidates.length < total && <button className="secondary" type="button" onClick={() => void load(shown + 100)}>{t("reanalysis.more")}</button>}
      </section>
    </section>
  );
}
