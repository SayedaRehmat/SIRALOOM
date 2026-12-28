"use client";
import { FormEvent, useEffect, useState } from "react";
import qrcode from "qrcode-generator";
import { useSessionSecurity } from "../../../../components/signing-password";
import { apiJson } from "../../../../lib/api-client";
import { localChangePassword } from "../../../../lib/auth-client";
import { useLanguage } from "../../../../lib/i18n";

function qrImage(text: string): string {
  const code = qrcode(0, "M");
  code.addData(text);
  code.make();
  return code.createDataURL(5, 12);
}

const PASSWORD_CHANGED = "siraloom.password-changed";

export default function AccountPage() {
  const { t, say } = useLanguage();
  const [security, reload] = useSessionSecurity();
  const [message, setMessage] = useState("");
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null);
  const [recovery, setRecovery] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  const attempt = async (work: () => Promise<void>) => {
    setBusy(true); setMessage("");
    try { await work(); } catch (e) { setMessage(e instanceof Error ? say(e.message) : t("account.failed")); } finally { setBusy(false); }
  };
  const [email, setEmail] = useState<{ set_up: boolean; wanted: boolean; address: string | null } | null>(null);
  useEffect(() => { apiJson("/auth/session").then(s => setEmail(s.email_messages ?? null)).catch(() => undefined); }, []);
  useEffect(() => {
    if (!window.sessionStorage.getItem(PASSWORD_CHANGED)) return;
    setMessage(t("account.passwordChanged"));
    const timer = window.setTimeout(() => window.sessionStorage.removeItem(PASSWORD_CHANGED), 3000);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const chooseEmail = (wanted: boolean) => void attempt(async () => {
    setEmail(await apiJson("/auth/email-messages", { method: "PUT", body: JSON.stringify({ wanted }) }));
    setMessage(t(wanted ? "account.emailOn" : "account.emailOff"));
  });
  const post = (path: string, body: object) => apiJson(`/auth/local${path}`, { method: "POST", body: JSON.stringify(body) });

  const changePassword = (event: FormEvent) => { event.preventDefault(); void attempt(async () => {
    if (next !== again) throw new Error(t("account.passwordsDiffer"));
    // The new session draws this page again: the confirmation has to survive that, or nobody sees that it worked.
    window.sessionStorage.setItem(PASSWORD_CHANGED, "1");
    try { await localChangePassword(current, next); } catch (e) { window.sessionStorage.removeItem(PASSWORD_CHANGED); throw e; }
    setCurrent(""); setNext(""); setAgain(""); setMessage(t("account.passwordChanged"));
  }); };
  const begin = (event: FormEvent) => { event.preventDefault(); void attempt(async () => {
    setSetup(await post("/second-factor/begin", { password })); setPassword(""); setCode("");
  }); };
  const confirm = (event: FormEvent) => { event.preventDefault(); void attempt(async () => {
    const result = await post("/second-factor/confirm", { code });
    setRecovery(result.recovery_codes); setSetup(null); setCode(""); reload(); setMessage(t("account.secondOn"));
  }); };
  const switchOff = (event: FormEvent) => { event.preventDefault(); void attempt(async () => {
    await post("/second-factor/off", { password, code });
    setPassword(""); setCode(""); setRecovery([]); reload(); setMessage(t("account.secondOffDone"));
  }); };

  return <div className="audit-page">
    <p className="eyebrow">{t("account.kicker")}</p><h1>{t("account.title")}</h1>
    {message && <p className="notice" role="status">{message}</p>}
    {security?.second_factor_setup_required && <p className="notice error-notice" role="alert">{t("account.secondRequired")}</p>}
    {security && !security.built_in_account && <p>{t("account.external")}</p>}
    {security?.built_in_account && <>
      <section className="panel"><h3>{t("account.password")}</h3>
        <form className="m10-form-grid" onSubmit={changePassword}>
          <label>{t("account.current")}<input type="password" autoComplete="current-password" value={current} onChange={e => setCurrent(e.target.value)} required /></label>
          <label>{t("account.new")}<input type="password" autoComplete="new-password" value={next} onChange={e => setNext(e.target.value)} required /></label>
          <label>{t("account.again")}<input type="password" autoComplete="new-password" value={again} onChange={e => setAgain(e.target.value)} required /></label>
          <button className="primary fit" disabled={busy}>{t("account.change")}</button>
        </form></section>
      <section className="panel"><h3>{t("account.second")}</h3>
        <p>{t("account.secondHelp")}</p>
        <p><span className={`badge ${security.second_factor ? "success" : "neutral"}`}>{security.second_factor ? t("account.isOn") : t("account.isOff")}</span>
          {security.second_factor && <small> {t("account.codesLeft")}: {security.recovery_codes_left}</small>}</p>
        {recovery.length > 0 && <div className="notice"><strong>{t("account.recovery")}</strong><p>{t("account.recoveryHelp")}</p>
          <pre className="recovery-codes" dir="ltr">{recovery.join("\n")}</pre></div>}
        {!security.second_factor && !setup && <form className="m10-form-grid" onSubmit={begin}>
          <label>{t("account.current")}<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
          <button className="primary fit" disabled={busy}>{t("account.setUp")}</button></form>}
        {setup && <form onSubmit={confirm}><ol><li>{t("account.scan")}</li><li>{t("account.enter")}</li></ol>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={qrImage(setup.uri)} alt={t("account.qr")} width={220} height={220} />
          <p><small>{t("account.byHand")} <code dir="ltr">{setup.secret.match(/.{1,4}/g)?.join(" ")}</code></small></p>
          <div className="m10-form-grid"><label>{t("account.code")}<input inputMode="numeric" autoComplete="one-time-code" value={code} onChange={e => setCode(e.target.value)} required /></label>
            <button className="primary fit" disabled={busy}>{t("account.switchOn")}</button></div></form>}
        {security.second_factor && <form className="m10-form-grid" onSubmit={switchOff}>
          <label>{t("account.current")}<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
          <label>{t("account.code")}<input autoComplete="one-time-code" value={code} onChange={e => setCode(e.target.value)} required /></label>
          <button className="secondary fit" disabled={busy}>{t("account.switchOff")}</button></form>}
      </section></>}
    {email && <section className="panel"><h3>{t("account.email")}</h3>
      <p>{t("account.emailHelp")}</p>
      {!email.set_up && <p className="notice">{t("account.emailNotSetUp")}</p>}
      <label className="check-line"><input type="checkbox" checked={email.wanted} disabled={busy} onChange={e => chooseEmail(e.target.checked)} />{t("account.emailWanted")} {email.address && <span dir="ltr">({email.address})</span>}</label>
    </section>}
  </div>;
}
