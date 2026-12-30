"use client";

import { useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import type { TranslationKey } from "../lib/messages";

type Row = { criterion: string; same: number; other_strength: number; rejected: number; not_looked_at: number; added: number };
type Data = { cases: number; variants: number; classes: Record<string, number>; criteria: Row[] };
const COLUMNS = ["same", "other_strength", "rejected", "not_looked_at", "added"] as const;

/** The laboratory's own decisions beside SIRALOOM's proposals, from finished work. */
export function Agreement() {
  const { t } = useLanguage();
  const [data, setData] = useState<Data | null>(null);
  const [message, setMessage] = useState("");
  const load = () => { setMessage(""); apiJson("/system/agreement").then(setData).catch(e => setMessage(e instanceof Error ? e.message : String(e))); };
  const share = (r: Row) => { const decided = r.same + r.other_strength + r.rejected; return decided ? `${Math.round(100 * r.same / decided)}%` : "—"; };
  return (
    <section className={`panel agreement${data ? "" : " no-print"}`}>
      <h2>{t("agreement.title")}</h2>
      <p>{t("agreement.lead")}</p>
      <div className="actions-row no-print"><button className="secondary" type="button" onClick={load}>{t("agreement.show")}</button></div>
      {message && <p className="form-message" role="alert">{message}</p>}
      {data && (data.variants === 0 ? <p>{t("agreement.none")}</p> : <>
        <p>{t("agreement.counted").replace("{v}", String(data.variants)).replace("{c}", String(data.cases))}</p>
        <p>{Object.entries(data.classes).map(([k, n]) => `${t(`known.agree.${k}` as TranslationKey)}: ${n}`).join(" · ")}</p>
        <div className="table-scroll"><table className="data-table">
          <thead><tr><th>{t("agreement.criterion")}</th><th>{t("agreement.share")}</th>{COLUMNS.map(c => <th key={c}>{t(`agreement.${c}` as TranslationKey)}</th>)}</tr></thead>
          <tbody>{data.criteria.map(r => <tr key={r.criterion}><td><strong>{r.criterion}</strong></td><td>{share(r)}</td>{COLUMNS.map(c => <td key={c}>{r[c]}</td>)}</tr>)}</tbody>
        </table></div>
        <small>{t("agreement.help")}</small>
      </>)}
    </section>
  );
}
