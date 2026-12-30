"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { apiJson } from "../../../../../lib/api-client";
import { useLanguage } from "../../../../../lib/i18n";
import { uiLocale } from "../../../../../lib/locale";
import { useLive } from "../../../../../lib/live";

type Signed = { case_id: string; case_identifier: string; analysis_id: string; report_version: number; signed_at: string };
type Row = { case_id: string; case_identifier: string; stage: string; age_days: number; overdue: boolean; analysis_id: string | null };

/** Every case waiting for the same kind of work, oldest first: variant review, or a report to sign. */
export default function Waiting() {
  const { t } = useLanguage();
  const router = useRouter();
  const reports = String(useParams()?.kind) === "reports";
  const stage = reports ? "AWAITING_SIGN_OUT" : "IN_REVIEW";
  const [rows, setRows] = useState<Row[] | null>(null);
  const [signed, setSigned] = useState<Signed[]>([]);
  const [error, setError] = useState("");
  const read = () => apiJson("/system/work-summary").then((d: any) => { setRows(d?.open_cases ?? []); setSigned(d?.signed ?? []); setError(""); }).catch(e => setError(e instanceof Error ? e.message : String(e)));
  useEffect(() => { void read(); }, []);
  useLive(read, 20);
  const open = (row: Pick<Row, "case_id" | "case_identifier" | "analysis_id">) => {
    window.localStorage.setItem("siraloom.case_id", row.case_id);
    window.localStorage.setItem("siraloom.case_identifier", row.case_identifier);
    if (row.analysis_id) window.localStorage.setItem("siraloom.analysis_id", row.analysis_id);
    window.dispatchEvent(new Event("siraloom-case"));
    router.push(reports ? "/app/reports" : "/app/review");
  };
  const shown = (rows ?? []).filter(r => r.stage === stage);
  return <div className="operations-dashboard">
    <header className="operations-heading"><div><h1>{t(reports ? "waiting.reports" : "waiting.review")}</h1><p className="quiet">{t(reports ? "waiting.reportsHelp" : "waiting.reviewHelp")}</p></div></header>
    {error && <div className="notice error-notice" role="alert">{error}</div>}
    <section className="panel">{rows === null ? <p className="quiet">{t("session.checking")}</p> : !shown.length ? <div className="empty small"><strong>{t("waiting.none")}</strong></div> :
      <table className="sl-table"><thead><tr><th>{t("work.case")}</th><th>{t("work.age")}</th><th /></tr></thead>
        <tbody>{shown.map(r => <tr key={r.case_id} className={r.overdue ? "overdue-row" : ""}><td><strong dir="ltr">{r.case_identifier}</strong></td><td>{r.age_days} {t("work.days")}{r.overdue ? ` · ${t("work.overdueOne")}` : ""}</td><td><button className="secondary" type="button" onClick={() => open(r)}>{t("dashboard.open")}</button></td></tr>)}</tbody></table>}
    </section>
    {reports && signed.length > 0 && <section className="panel"><h2>{t("waiting.signed")}</h2>
      <table className="sl-table"><thead><tr><th>{t("work.case")}</th><th>{t("waiting.signedOn")}</th><th>{t("reports.versionLabel")}</th><th /></tr></thead>
        <tbody>{signed.map(r => <tr key={r.case_id}><td><strong dir="ltr">{r.case_identifier}</strong></td><td>{new Date(r.signed_at).toLocaleString(uiLocale())}</td><td>{r.report_version}</td><td><button className="secondary" type="button" onClick={() => open(r)}>{t("dashboard.open")}</button></td></tr>)}</tbody></table>
    </section>}
  </div>;
}
