"use client";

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

export default function AuditPage() {
  const { label: pretty } = useLanguage();
  const { t } = useLanguage();
  const [cases, setCases] = useState<any[]>([]);
  const [selectedCase, setSelectedCase] = useState("");
  const [events, setEvents] = useState<any[]>([]);
  const [eventsCaseId, setEventsCaseId] = useState("");
  const [message, setMessage] = useState("");
  const casesRequest = useRef(0);
  const auditRequest = useRef(0);

  const loadCases = async () => {
    const request = ++auditRequest.current;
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
  useEffect(() => {
    const request = ++casesRequest.current;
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
      <div className="audit-case-grid">{cases.map(c => <button key={c.case_id} className={selectedCase === c.case_id ? "case-registry-item selected" : "case-registry-item"} onClick={() => { setSelectedCase(c.case_id); window.localStorage.setItem("siraloom.case_id", c.case_id); window.localStorage.setItem("siraloom.case_identifier", c.case_identifier); }}><span><strong>{c.case_identifier}</strong><small>{pretty(c.status)} · {c.analyses?.length ?? 0} {t("audit.analysesCount")}</small></span><span><small>{c.updated_at ? new Date(c.updated_at).toLocaleString(uiLocale()) : ""}</small></span></button>)}</div>}
    </section>
    <section className="panel"><div className="panel-head"><div><p className="eyebrow">{t("audit.timeline")}</p><h2>{visibleEvents.length} {t("audit.eventsCount")}</h2></div></div>
      {!visibleEvents.length ? <div className="empty"><strong>{t("audit.eventsNone")}</strong><p>{t("audit.selectHelp")}</p></div> :
      <div className="audit-timeline">{visibleEvents.slice().reverse().map((e: any) => <details className="audit-event" key={e.event_id}><summary><span>{e.occurred_at ? new Date(e.occurred_at).toLocaleString(uiLocale()) : "—"}</span><strong>{pretty(e.event_type)}</strong><small>{e.actor_type ?? "SYSTEM"} · {e.actor_id ?? "siraloom"}{e.operation ? ` · ${e.operation}` : ""}</small></summary><pre className="audit-json">{JSON.stringify({ before_state:e.before_state, after_state:e.after_state, input_artifacts:e.input_artifacts, output_artifacts:e.output_artifacts, software:e.software, workflow:e.workflow, resource_versions:e.resource_versions, subject:{type:e.subject_type,id:e.subject_id}, reason:e.reason }, null, 2)}</pre></details>)}</div>}
    </section>
  </div>;
}
