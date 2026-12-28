"use client";

import { FormEvent, useEffect, useState } from "react";
import { Brand } from "../../../components/brand";
import { LanguageSwitcher } from "../../../components/language-switcher";
import { LicenseConsent, TERMS_VERSION } from "../../../components/license-consent";
import { loadPlatform, localBootstrap } from "../../../lib/auth-client";
import { useLanguage } from "../../../lib/i18n";

/** One-time installation setup: creates the first laboratory and its administrator. */
export default function InstallationSetup() {
  const { t } = useLanguage();
  const [available, setAvailable] = useState<boolean | null>(null);
  const [organization, setOrganization] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [minLength, setMinLength] = useState(12);
  const [message, setMessage] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    loadPlatform().then((platform) => {
      setAvailable(Boolean(platform.setup_required) && platform.identity.provider === "local");
      setMinLength(platform.identity.min_password_length ?? 12);
    }).catch(() => setAvailable(false));
  }, []);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (password !== confirm) { setMessage(t("setup.passwordMismatch")); return; }
    setBusy(true); setMessage("");
    try {
      await localBootstrap({ organization_name: organization.trim(), email: email.trim(), password, display_name: displayName.trim() || undefined, accepted_terms: accepted ? TERMS_VERSION : undefined });
      window.location.assign("/app/dashboard");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("setup.failed"));
    } finally { setBusy(false); }
  };

  if (available === null) return <main className="loading">{t("session.checking")}</main>;
  if (!available) return (
    <main className="auth-page"><Brand /><LanguageSwitcher className="auth-language" /><section className="auth-card">
      <h1>{t("setup.completeTitle")}</h1><p>{t("setup.completeBody")}</p>
      <a className="button" href="/login">{t("onboarding.returnSignIn")}</a>
    </section></main>
  );

  return (
    <main className="auth-page"><Brand /><LanguageSwitcher className="auth-language" />
      <form className="auth-card" onSubmit={submit}>
        <p className="eyebrow">{t("setup.eyebrow")}</p>
        <h1>{t("setup.title")}</h1>
        <p>{t("setup.body")}</p>
        <label>{t("setup.organization")}<input value={organization} onChange={e => setOrganization(e.target.value)} minLength={2} required /></label>
        <label>{t("setup.displayName")}<input value={displayName} onChange={e => setDisplayName(e.target.value)} /></label>
        <label>{t("auth.email")}<input type="email" autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} required /></label>
        <label>{t("auth.password")}<input type="password" autoComplete="new-password" minLength={minLength} value={password} onChange={e => setPassword(e.target.value)} required /></label>
        <label>{t("setup.confirmPassword")}<input type="password" autoComplete="new-password" minLength={minLength} value={confirm} onChange={e => setConfirm(e.target.value)} required /></label>
        <p>{t("setup.passwordPolicy").replace("{n}", String(minLength))}</p>
        <LicenseConsent accepted={accepted} onChange={setAccepted} laboratory />
        {message && <p className="form-message" role="status">{message}</p>}
        <button className="button" disabled={busy || !accepted}>{busy ? t("auth.working") : t("setup.create")}</button>
      </form>
    </main>
  );
}
