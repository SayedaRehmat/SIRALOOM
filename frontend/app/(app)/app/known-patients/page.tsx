"use client";

import { useState } from "react";
import { Agreement } from "../../../../components/agreement";
import { apiJson } from "../../../../lib/api-client";
import { useLanguage } from "../../../../lib/i18n";
import { confidence, readKnown, type KnownRow } from "../../../../lib/known-patients";
import { uiLocale } from "../../../../lib/locale";
import type { TranslationKey } from "../../../../lib/messages";

type Result = { case: string; variant: string; expected: string | null; status: string; found: boolean | number | null; place: number | null; class_siraloom: string | null; class_approved: string | null; agreement: string | null; closed?: boolean; others?: string[] };
const EXAMPLE = "CASE-001;ASXL1 c.1210C>T;P\nCASE-002;20-34292357-C-T;LP\nCASE-003;;NEGATIVE";

/** The laboratory's own verification: known answers beside what SIRALOOM found. */
export default function KnownPatients() {
  const { t, label } = useLanguage();
  const [text, setText] = useState("");
  const [results, setResults] = useState<Result[]>([]);
  const [progress, setProgress] = useState("");
  const [message, setMessage] = useState("");
  const [when, setWhen] = useState("");

  const run = async () => {
    const { rows, wrong } = readKnown(text);
    setResults([]); setMessage(wrong.length ? `${t("known.wrongLines")} ${wrong.join(", ")}` : "");
    if (!rows.length || wrong.length) return;
    const cases = [...new Set(rows.map(r => r.case))], all: Result[] = [];
    try {
      for (const [i, name] of cases.entries()) {
        setProgress(`${i + 1} / ${cases.length}`);
        const answer = await apiJson("/system/known-patients", { method: "POST", body: JSON.stringify({ case: name, rows: rows.filter((r: KnownRow) => r.case === name).map(({ variant, expected }) => ({ variant, expected })) }) });
        all.push(...answer.results.map((r: Omit<Result, "case">) => ({ ...r, case: name })));
        setResults([...all]);
      }
      setWhen(new Date().toLocaleString(uiLocale()));
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setProgress(""); }
  };
  const looked = results.filter(r => ["FOUND", "FOUND_NOT_A_CANDIDATE", "NOT_FOUND"].includes(r.status));
  const found = looked.filter(r => r.found), judged = results.filter(r => r.agreement);
  const count = (...kinds: string[]) => judged.filter(r => kinds.includes(r.agreement ?? "")).length;
  const share = (n: number, of: number) => { const [low, high] = confidence(n, of); return `${n} / ${of} (${(100 * n / of).toFixed(1)}%; 95%: ${low.toFixed(1)}–${high.toFixed(1)}%)`; };
  const status = (r: Result) => t(`known.status.${r.status}` as TranslationKey);
  const download = () => {
    const cell = (v: unknown) => { const s = String(v ?? ""); return `"${(/^[=+\-@]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`; };
    const head = [t("known.case"), t("known.variant"), t("known.expected"), t("known.result"), t("known.place"), "SIRALOOM", t("known.approved"), t("known.agreement")];
    const lines = results.map(r => [r.case, r.variant, r.expected && label(r.expected), status(r) + (r.status === "NEGATIVE" ? `: ${r.found}` : ""), r.place ?? (r.class_approved || r.closed ? t("known.decided") : ""), r.class_siraloom && label(r.class_siraloom), r.class_approved && label(r.class_approved), r.agreement && t(`known.agree.${r.agreement}` as TranslationKey)]);
    const a = document.createElement("a"), url = URL.createObjectURL(new Blob(["\ufeff" + [head, ...lines].map(l => l.map(cell).join(",")).join("\r\n")], { type: "text/csv" }));
    a.href = url; a.download = `known-patients-${new Date().toISOString().slice(0, 10)}.csv`; a.click(); URL.revokeObjectURL(url);
  };
  return (
    <section className="page-stack known-patients">
      <header className="page-header"><div className="section-kicker">{t("known.kicker")}</div><h1>{t("nav.knownPatients")}</h1></header>
      <section className="panel no-print">
        <h2>{t("known.title")}</h2>
        <p>{t("known.lead")}</p>
        <label>{t("known.list")}<textarea rows={7} dir="ltr" value={text} onChange={e => setText(e.target.value)} placeholder={EXAMPLE} /></label>
        <small>{t("known.listHelp")}</small>
        <div className="actions-row">
          <label className="secondary button">{t("known.file")}<input type="file" accept=".csv,.txt,.tsv" hidden onChange={e => { const f = e.target.files?.[0]; if (f) void f.text().then(setText); e.target.value = ""; }} /></label>
          <button className="primary" disabled={!text.trim() || !!progress} onClick={() => void run()}>{t("known.compare")}</button>
          {progress && <span role="status">{progress}</span>}
        </div>
        {message && <p className="form-message" role="alert">{message}</p>}
      </section>
      <Agreement />
      {results.length > 0 && <section className="panel">
        <h2>{t("known.summary")}</h2>{when && <small>{when}</small>}
        {looked.length > 0 && <p>{t("known.foundOf")}: <strong>{share(found.length, looked.length)}</strong></p>}
        {judged.length > 0 && <p>{t("known.sameSide")}: <strong>{share(count("SAME", "SAME_SIDE"), judged.length)}</strong> · {t("known.agree.SAME")}: <strong>{count("SAME")}</strong> · {t("known.agree.OPPOSITE")}: <strong>{count("OPPOSITE")}</strong></p>}
        <small>{t("known.meaning")}</small>
        <div className="table-scroll"><table className="data-table">
          <thead><tr><th>{t("known.case")}</th><th>{t("known.variant")}</th><th>{t("known.expected")}</th><th>{t("known.result")}</th><th>{t("known.place")}</th><th>SIRALOOM</th><th>{t("known.approved")}</th><th>{t("known.agreement")}</th></tr></thead>
          <tbody>{results.map((r, i) => <tr key={i}>
            <td>{r.case}</td><td><bdi>{r.variant || "—"}</bdi></td><td>{r.expected ? label(r.expected) : "—"}</td>
            <td>{status(r)}{r.status === "NEGATIVE" && <>: {String(r.found)}{r.others?.length ? <><br /><small><bdi>{r.others.join(", ")}</bdi></small></> : null}</>}</td>
            <td>{r.place ?? (r.class_approved || r.closed ? t("known.decided") : "—")}</td><td>{r.class_siraloom ? label(r.class_siraloom) : "—"}</td><td>{r.class_approved ? label(r.class_approved) : "—"}</td>
            <td>{r.agreement ? <span className={`badge ${r.agreement.startsWith("SAME") ? "success" : r.agreement === "OPPOSITE" ? "danger" : "neutral"}`}>{t(`known.agree.${r.agreement}` as TranslationKey)}</span> : "—"}</td>
          </tr>)}</tbody></table></div>
        <div className="actions-row no-print"><button className="secondary" disabled={!!progress} onClick={download}>{t("known.download")}</button><button className="secondary" disabled={!!progress} onClick={() => window.print()}>{t("known.print")}</button></div>
      </section>}
    </section>
  );
}
