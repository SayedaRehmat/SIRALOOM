"use client";

import { FormEvent, useState } from "react";
import { LicenseConsent, TERMS_VERSION } from "../../../components/license-consent";
import { SiteShell } from "../../../components/site-shell";
import { EMAIL } from "../../../lib/contact";
import { useLanguage } from "../../../lib/i18n";

const MAIL = EMAIL;

/** The download link is sent only after this: the laboratory accepts the agreement, and its own email is the proof. */
export default function GetSiraloom() {
  const { t } = useLanguage();
  const [laboratory, setLaboratory] = useState("");
  const [name, setName] = useState("");
  const [plan, setPlan] = useState("Free trial");
  const [wish, setWish] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [mail, setMail] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!accepted) return;
    const text = [`Laboratory: ${laboratory.trim()}`, `Name: ${name.trim()}`, `Plan: ${plan}${plan === "Custom plan" ? ` (${wish.trim()})` : ""}`, `Date: ${new Date().toISOString().slice(0, 10)}`, "",
      `I have read the SIRALOOM License Agreement and Terms of Use, version ${TERMS_VERSION}, and I accept it for this laboratory.`,
      "Please send me the download link."].join("\n");
    setMail(text);
    window.location.href = `mailto:${MAIL}?subject=${encodeURIComponent(`SIRALOOM: ${plan}, ${laboratory.trim()}`)}&body=${encodeURIComponent(text)}`;
  };

  return <SiteShell><main>
    <section className="page-head"><div className="sl-wrap"><h1>{t("get.title")}</h1><p className="lede">{t("get.lead")}</p></div></section>
    <section className="section"><div className="sl-wrap">
      <form className="get-form" onSubmit={submit}>
        <label>{t("setup.organization")}<input value={laboratory} onChange={e => setLaboratory(e.target.value)} minLength={2} maxLength={160} required /></label>
        <label>{t("setup.displayName")}<input value={name} onChange={e => setName(e.target.value)} minLength={2} maxLength={120} autoComplete="name" required /></label>
        <label>{t("get.plan")}<select value={plan} onChange={e => setPlan(e.target.value)}>
          <option value="Free trial">{t("get.trial")}</option><option>Essential</option><option>Professional</option><option>Advanced</option><option value="Custom plan">{t("get.custom")}</option><option>Enterprise</option></select></label>
        {plan === "Custom plan" && <label>{t("get.wish")}<input value={wish} onChange={e => setWish(e.target.value)} maxLength={300} placeholder={t("get.wishExample")} required /></label>}
        <LicenseConsent accepted={accepted} onChange={setAccepted} laboratory />
        <button className="btn btn-primary" disabled={!accepted}>{t("get.send")}</button>
        {mail && <div role="status"><p>{t("get.copy")} <a href={`mailto:${MAIL}`}>{MAIL}</a></p><pre dir="ltr">{mail}</pre></div>}
      </form>
    </div></section>
  </main></SiteShell>;
}
