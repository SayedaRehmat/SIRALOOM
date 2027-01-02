"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { uiLocale } from "../lib/locale";
import type { TranslationKey } from "../lib/messages";
import { canFinalizeClinicalReports } from "../lib/report-permissions.mjs";

type Group = { code: string; count: number; statement_required: boolean; named_in_report?: boolean; examples?: Record<string, unknown>[] };
type Disposition = {
  source_records: number | null; variants: number | null; groups: Group[]; statement_counts: Record<string, number>;
  statement: { reason: string; at: string } | null; statement_missing: boolean;
};

/** Every record of the delivered file and what happened to it; the signatory's statement for what is outside the test. */
export function RecordsInFile({ analysisId }: { analysisId: string }) {
  const { t, say } = useLanguage();
  const [data, setData] = useState<Disposition | null>(null);
  const [role, setRole] = useState("");
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    let current = true;
    setData(null); setMessage("");
    apiJson(`/analyses/${analysisId}/quality/records`).then(d => { if (current) setData(d); }).catch(e => { if (current) setMessage(e instanceof Error ? e.message : String(e)); });
    apiJson("/auth/session").then(s => { if (current) setRole(s.role ?? ""); }).catch(() => undefined);
    return () => { current = false; };
  }, [analysisId]);

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!data) return;
    try {
      setData(await apiJson(`/analyses/${analysisId}/quality/records/statement`, { method: "POST", body: JSON.stringify({ counts: data.statement_counts, reason: reason.trim() }) }));
      setReason(""); setMessage(t("quality.recordStatementSaved"));
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  if (!data?.source_records && !data?.groups.length) return message ? <p className="form-message" role="status">{message}</p> : null;
  const handling = (g: Group) => g.statement_required ? "quality.recordStated" : g.named_in_report || g.examples || g.code === "NON_PRIMARY" ? "quality.recordNamed" : "quality.recordInfo";
  return (
    <section className="panel">
      <div className="panel-head"><h3>{t("quality.records")}</h3>
        <span className="muted">{(data.source_records ?? 0).toLocaleString(uiLocale())} {t("quality.recordsTotal")} · {(data.variants ?? 0).toLocaleString(uiLocale())} {t("quality.recordsVariants")}</span></div>
      <p><small>{t("quality.recordsHelp")}</small></p>
      {data.groups.length ? <div className="table-scroll"><table className="data-table">
        <thead><tr><th>{t("quality.recordKind")}</th><th>{t("quality.recordCount")}</th><th>{t("quality.recordHandling")}</th></tr></thead>
        <tbody>{data.groups.map(g => <tr key={g.code}><td>{t(`quality.kind_${g.code}` as TranslationKey)}
          {!!g.examples?.length && <details><summary>{t("quality.recordShow")}</summary><ul>{g.examples.map((x, i) => <li key={i}><bdi>{[x.chrom ?? x.chr, x.pos].filter(Boolean).join(":")}</bdi> {say(String(x.reason ?? x.detail ?? ""))}</li>)}</ul></details>}</td>
          <td>{g.count.toLocaleString(uiLocale())}</td><td>{t(handling(g))}</td></tr>)}</tbody></table></div> : <p>{t("quality.recordsAll")}{data.source_records && data.variants && data.variants > data.source_records ? ` ${t("quality.recordsSplit")}` : ""}</p>}
      {data.statement && <p><strong>{t("quality.recordStatementDone")}:</strong> {data.statement.reason}</p>}
      {data.statement_missing && (canFinalizeClinicalReports(role)
        ? <form onSubmit={save}><label>{t("quality.recordStatement")}<textarea required minLength={10} rows={2} value={reason} onChange={e => setReason(e.target.value)} placeholder={t("quality.recordStatementPlaceholder")} /></label>
          <button type="submit" className="primary">{t("quality.recordStatementSave")}</button></form>
        : <p className="quiet">{t("quality.recordStatementRole")}</p>)}
      {message && <p className="form-message" role="status">{message}</p>}
    </section>
  );
}
