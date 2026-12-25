"use client";
import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

/** Whether email works, tried for real: the answer of the mail server in plain words. */
export function EmailSettings() {
  const { t, say } = useLanguage();
  const [setUp, setSetUp] = useState<boolean | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { apiJson("/auth/session").then(s => setSetUp(Boolean(s.email_messages?.set_up))).catch(() => undefined); }, []);
  const test = async () => {
    setBusy(true); setMessage("");
    try { const r = await apiJson("/auth/email-messages/test", { method: "POST" }); setMessage(`${t("settings.emailSent")} ${r.sent_to}`); }
    catch (e) { setMessage(e instanceof Error ? say(e.message) : ""); } finally { setBusy(false); }
  };
  if (setUp === null) return null;
  return <section className="panel" id="email"><h3>{t("settings.emailTitle")}</h3>
    <p>{t(setUp ? "settings.emailState" : "settings.emailMissing")}</p>
    {setUp && <button className="secondary fit" disabled={busy} onClick={() => void test()}>{t("settings.emailTest")}</button>}
    {message && <p className="notice" role="status">{message}</p>}
  </section>;
}
