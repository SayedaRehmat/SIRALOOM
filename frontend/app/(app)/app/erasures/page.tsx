"use client";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useSessionSecurity } from "../../../../components/signing-password";
import { apiJson } from "../../../../lib/api-client";
import { uiLocale } from "../../../../lib/locale";
import { ERASE_ROLES, useMyRole } from "../../../../lib/my-role";
import { useLanguage } from "../../../../lib/i18n";

type Preview = { case_id: string; case_identifier: string; files: number; bytes: number; analyses: number; signed_reports: number; working: boolean; legal_bases: string[] };
type Erasure = { erasure_id: string; status: string; error: string | null; legal_basis: string; requested_by: string | null; created_at: string;
  removed: { rows?: number; files?: number; audit_entries?: number } };

export default function ErasuresPage() {
  const { t, say, label } = useLanguage();
  const [security] = useSessionSecurity();
  const [preview, setPreview] = useState<Preview | null>(null);
  const [rows, setRows] = useState<Erasure[] | null>(null);
  const [asked, setAsked] = useState("");
  const [typed, setTyped] = useState("");
  const [basis, setBasis] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const list = useCallback((identifier = "") => apiJson(`/patient-erasures${identifier ? `?identifier=${encodeURIComponent(identifier)}` : ""}`)
    .then(d => setRows(d.erasures)).catch(e => setMessage(say(e.message))), [say]);
  const role = useMyRole(), may = !!role && ERASE_ROLES.includes(role);
  useEffect(() => {
    if (!may) return;
    void list();
    const id = window.localStorage.getItem("siraloom.case_id");
    if (id) apiJson(`/cases/${id}/erasure`).then(setPreview).catch(() => setPreview(null));
  }, [list, may]);
  const open = rows?.some(r => r.status === "REQUESTED" || r.status === "FILES") ?? false;
  useEffect(() => {
    if (!open) return;
    const timer = window.setInterval(() => void list(), 3000);
    return () => window.clearInterval(timer);
  }, [open, list]);

  const erase = async (event: FormEvent) => {
    event.preventDefault();
    if (!preview) return;
    setBusy(true); setMessage("");
    try {
      await apiJson(`/cases/${preview.case_id}/erasure`, { method: "POST", body: JSON.stringify({ case_identifier: typed, legal_basis: basis, password }) });
      for (const key of ["siraloom.case_id", "siraloom.case_identifier", "siraloom.analysis_id"]) window.localStorage.removeItem(key);
      window.dispatchEvent(new Event("siraloom-case"));
      setPreview(null); setTyped(""); setBasis(""); setMessage(t("erase.started")); await list();
    } catch (e) { setMessage(e instanceof Error ? say(e.message) : t("erase.failed")); } finally { setBusy(false); setPassword(""); }
  };

  return <div className="audit-page">
    <p className="eyebrow">{t("erase.kicker")}</p><h1>{t("erase.title")}</h1><p>{t("erase.intro")}</p>
    <p className="notice error-notice">{t("erase.law")}</p><p className="notice">{t("erase.elsewhere")}</p>
    {message && <p className="notice" role="status">{message}</p>}
    {role && !may && <p className="notice" role="note">{t("role.eraseOnly")}</p>}
    {may && <><section className="panel"><h3>{t("erase.case")}</h3>
      {!preview ? <p>{t("erase.noCase")}</p> : <form onSubmit={erase}>
        <p><strong dir="ltr">{preview.case_identifier}</strong> · {t("erase.analyses")}: {preview.analyses} · {t("erase.files")}: {preview.files} (<span dir="ltr">{(preview.bytes / 1e6).toLocaleString(uiLocale(), { maximumFractionDigits: 1 })} MB</span>) · {t("erase.signed")}: {preview.signed_reports}</p>
        {preview.working && <p className="notice error-notice">{t("erase.working")}</p>}
        <div className="m10-form-grid">
          <label>{t("erase.type")}<input value={typed} onChange={e => setTyped(e.target.value)} autoComplete="off" required /></label>
          <label>{t("erase.why")}<select value={basis} onChange={e => setBasis(e.target.value)} required><option value="">{t("erase.choose")}</option>
            {preview.legal_bases.map(b => <option key={b} value={b}>{label(b)}</option>)}</select></label>
          {security?.password_at_signing && <label>{t("signing.password")}<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required />
            <small>{t("erase.passwordHelp")}</small></label>}
          <button className="primary fit" disabled={busy || preview.working || typed.trim() !== preview.case_identifier.trim() || !basis}>{t("erase.button")}</button>
        </div></form>}
    </section>
    <section className="panel"><h3>{t("erase.list")}</h3><p>{t("erase.listHelp")}</p>
      <form className="m10-form-grid" onSubmit={e => { e.preventDefault(); void list(asked.trim()); }}>
        <label>{t("erase.check")}<input value={asked} onChange={e => setAsked(e.target.value)} autoComplete="off" /></label>
        <button className="secondary fit">{t("erase.find")}</button></form>
      {rows && !rows.length && <p>{t("erase.none")}</p>}
      {rows && rows.length > 0 && <div className="table-wrap"><table><thead><tr><th>{t("erase.when")}</th><th>{t("erase.who")}</th><th>{t("erase.why")}</th><th>{t("erase.state")}</th><th>{t("erase.removed")}</th></tr></thead>
        <tbody>{rows.map(r => <tr key={r.erasure_id}><td>{new Date(r.created_at).toLocaleString(uiLocale())}</td><td>{r.requested_by ?? "—"}</td><td>{label(r.legal_basis)}</td>
          <td>{label(`ERASURE_${r.status}`)}{r.error && <small> · {say(r.error)}</small>}</td>
          <td>{r.removed.rows == null ? "—" : `${r.removed.rows} ${t("erase.rows")} · ${r.removed.files ?? 0} ${t("erase.filesWord")} · ${r.removed.audit_entries ?? 0} ${t("erase.entries")}`}</td></tr>)}</tbody></table></div>}
    </section></>}</div>;
}
