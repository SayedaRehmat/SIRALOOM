"use client";

import { useLive } from "../../../../lib/live";
import { refusalText } from "../../../../lib/server-text";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { getAccessToken } from "../../../../lib/auth-client";
import { API_BASE } from "../../../../lib/api-base";
import { useLanguage } from "../../../../lib/i18n";
import { isWorkspaceCaseReady } from "../../../../lib/workspace-context.mjs";
import { uiLocale } from "../../../../lib/locale";



async function apiFetch(path: string) {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  const text = await response.text();
  let body: any = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!response.ok) throw new Error(refusalText(body, response.status));
  return body;
}

/** Newest first; the same automatic step repeated without anything between is one line with its count. */
function grouped(events: any[]): Array<{ event: any; times: number }> {
  const rows: Array<{ event: any; times: number }> = [];
  for (const event of events.slice().reverse()) {
    const last = rows[rows.length - 1];
    if (last && last.event.event_type === event.event_type && event.actor_type !== "HUMAN" && last.event.actor_type !== "HUMAN" && !event.reason && !last.event.reason) last.times += 1;
    else rows.push({ event, times: 1 });
  }
  return rows;
}

export default function AuditPage() {
  const { label: pretty, say } = useLanguage();
  const { t } = useLanguage();
  const [cases, setCases] = useState<any[]>([]);
  const [selectedCase, setSelectedCase] = useState("");
  const [events, setEvents] = useState<any[]>([]);
  const [eventsCaseId, setEventsCaseId] = useState("");
  const [message, setMessage] = useState("");
  const casesRequest = useRef(0);
  const auditRequest = useRef(0);

  const loadCases = async () => {
    const request = ++casesRequest.current;
    try {
      const rows = await apiFetch("/cases");
      if (request !== casesRequest.current) return;
      setCases(Array.isArray(rows) ? rows : []);
      const stored = window.localStorage.getItem("siraloom.case_id") ?? "";
      const first = (Array.isArray(rows) ? rows : []).find((x: any) => x.case_id === stored) ?? rows?.[0];
      if (first) setSelectedCase(first.case_id);
      else setSelectedCase("");
    } catch (e) { if (request === casesRequest.current) setMessage(e instanceof Error ? e.message : t("audit.casesLoadFailed")); }
  };

  useEffect(() => { loadCases(); }, []);
  useLive(async () => {
    const request = auditRequest.current;
    if (!selectedCase || eventsCaseId !== selectedCase) return;
    const rows = await apiFetch(`/cases/${selectedCase}/audit`).catch(() => null);
    if (Array.isArray(rows) && request === auditRequest.current) setEvents(rows);
  }, 20);
  useEffect(() => {
    const request = ++auditRequest.current;
    let cancelled = false;
    setEvents([]);
    setEventsCaseId("");
    if (!selectedCase) return () => { cancelled = true; };
    apiFetch(`/cases/${selectedCase}/audit`)
      .then((rows) => {
        if (cancelled || request !== auditRequest.current) return;
        setEvents(Array.isArray(rows) ? rows : []);
        setEventsCaseId(selectedCase);
      })
      .catch((e) => {
        if (!cancelled && request === auditRequest.current) setMessage(e instanceof Error ? e.message : t("audit.historyLoadFailed"));
      });
    return () => { cancelled = true; };
  }, [selectedCase]);

  const visibleEvents = selectedCase && isWorkspaceCaseReady(selectedCase, eventsCaseId) ? events : [];

  return <div className="audit-page">
    <header className="page-heading"><div><p className="eyebrow">{t("audit.eyebrow")}</p><h1>{t("audit.title")}</h1><p className="lead">{t("audit.lead")}</p></div><Link className="secondary link-button" href="/app/workspace">{t("audit.open")}</Link></header>
    {message && <div className="notice error-notice">{message}</div>}
    <section className="panel">
      <div className="panel-head"><div><p className="eyebrow">{t("audit.history")}</p><h2>{cases.length} {t("audit.casesCount")}</h2></div><button className="secondary" onClick={loadCases}>{t("audit.refresh")}</button></div>
      {!cases.length ? <div className="empty"><strong>{t("audit.none")}</strong><p>{t("audit.help")}</p><Link className="primary link-button" href="/app/cases">{t("audit.openCases")}</Link></div> :
      <label>{t("work.case")}<select value={selectedCase} onChange={(e) => { const c = cases.find((x) => x.case_id === e.target.value); if (!c) return; setSelectedCase(c.case_id); window.localStorage.setItem("siraloom.case_id", c.case_id); window.localStorage.setItem("siraloom.case_identifier", c.case_identifier); window.localStorage.removeItem("siraloom.analysis_id"); window.dispatchEvent(new Event("siraloom-case")); }}>{cases.map((c) => <option key={c.case_id} value={c.case_id}>{c.case_identifier}</option>)}</select></label>}
    </section>
    <section className="panel"><div className="panel-head"><div><p className="eyebrow">{t("audit.timeline")}</p><h2>{visibleEvents.length} {t("audit.eventsCount")}</h2></div></div>
      {!visibleEvents.length ? <div className="empty"><strong>{t("audit.eventsNone")}</strong><p>{t("audit.selectHelp")}</p></div> :
      <div className="audit-timeline audit-full">{grouped(visibleEvents).map(({ event: e, times }) => <details className="audit-event" key={e.event_id}><summary><span>{e.occurred_at ? new Date(e.occurred_at).toLocaleString(uiLocale()) : "—"}</span><strong>{pretty(e.event_type)}{times > 1 ? ` × ${times}` : ""}</strong><small>{e.actor_name ?? (e.actor_type === "HUMAN" ? e.actor_id : t("audit.automatic"))}{e.reason ? ` · ${say(String(e.reason))}` : ""}</small></summary><pre className="audit-json">{JSON.stringify({ before_state:e.before_state, after_state:e.after_state, input_artifacts:e.input_artifacts, output_artifacts:e.output_artifacts, software:e.software, workflow:e.workflow, resource_versions:e.resource_versions, subject:{type:e.subject_type,id:e.subject_id}, reason:e.reason }, null, 2)}</pre></details>)}</div>}
    </section>
  </div>;
}
