"use client";

import { refusalText } from "../../../../lib/server-text";
import { FormEvent, useEffect, useState } from "react";
import { onAuthStateChanged, reload, sendEmailVerification, signOut, User } from "firebase/auth";
import { Brand } from "../../../../components/brand";
import { LanguageSwitcher } from "../../../../components/language-switcher";
import { LicenseConsent, TERMS_VERSION } from "../../../../components/license-consent";
import { firebaseAuth, firebaseConfigured } from "../../../../lib/firebase";
import { useLanguage } from "../../../../lib/i18n";
import { attemptSignOut } from "../../../../lib/signout.mjs";
import { API_BASE } from "../../../../lib/api-base";
import { getAccessToken, identityProvider, localAcceptInvitation, oidcSignIn, SecondStepNeeded, type IdentityProvider } from "../../../../lib/auth-client";

export default function InvitationAcceptancePage() {
  const [provider, setProvider] = useState<IdentityProvider | null>(null);
  useEffect(() => { identityProvider().then(setProvider).catch(() => setProvider("firebase")); }, []);
  const { t } = useLanguage();
  if (provider === null) return <main className="loading">{t("invite.checking")}</main>;
  if (provider === "local") return <LocalInvitationAcceptance />;
  if (provider === "oidc") return <OidcInvitationAcceptance />;
  return <FirebaseInvitationAcceptance />;
}

function OidcInvitationAcceptance() {
  const { t } = useLanguage();
  const [signedIn, setSignedIn] = useState<boolean | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => { getAccessToken().then((token) => setSignedIn(Boolean(token))); }, []);

  async function accept() {
    const token = new URLSearchParams(window.location.search).get("token") ?? "";
    if (!token) { setMessage(t("invite.tokenMissing")); return; }
    setBusy(true); setMessage("");
    try {
      const bearer = await getAccessToken();
      if (!bearer) { setSignedIn(false); return; }
      const response = await fetch(`${API_BASE}/auth/invitations/accept`, {
        method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${bearer}` }, body: JSON.stringify({ token, accepted_terms: accepted ? TERMS_VERSION : undefined }),
      });
      const body = await response.json().catch(() => null);
      if (!response.ok) throw new Error(refusalText(body, response.status));
      window.location.assign("/app/dashboard");
    } catch (error) { setMessage(error instanceof Error ? error.message : t("invite.acceptFailed")); }
    finally { setBusy(false); }
  }

  if (signedIn === null) return <main className="loading">{t("invite.checking")}</main>;
  return (
    <main className="auth-page"><Brand /><LanguageSwitcher className="auth-language" /><section className="auth-card">
      <p className="eyebrow">{t("invite.eyebrow")}</p><h1>{t("invite.title")}</h1>
      <p>{t("invite.description")}</p>
      {signedIn
        ? <><LicenseConsent accepted={accepted} onChange={setAccepted} /><button className="button" onClick={accept} disabled={busy || !accepted}>{busy ? t("invite.accepting") : t("invite.accept")}</button></>
        : <button className="button" onClick={() => void oidcSignIn(window.location.pathname + window.location.search)}>{t("auth.oidc.signIn")}</button>}
      {message && <p className="form-message" role="status">{message}</p>}
    </section></main>
  );
}

function LocalInvitationAcceptance() {
  const { t } = useLanguage();
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [askCode, setAskCode] = useState(false);   // a colleague who comes back and has a second step
  const [code, setCode] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useEffect(() => { setToken(new URLSearchParams(window.location.search).get("token") ?? ""); }, []);

  async function accept(event: FormEvent) {
    event.preventDefault();
    if (!token) { setMessage(t("invite.tokenMissing")); return; }
    setBusy(true); setMessage("");
    try {
      await localAcceptInvitation({ token, email: email.trim(), password, display_name: displayName.trim() || undefined, code: code.trim() || undefined, accepted_terms: accepted ? TERMS_VERSION : undefined });
      window.localStorage.removeItem("siraloom.case_id");
      window.localStorage.removeItem("siraloom.analysis_id");
      window.location.assign("/app/dashboard");
    } catch (error) {
      if (error instanceof SecondStepNeeded) { setAskCode(true); setCode(""); }
      setMessage(error instanceof Error ? error.message : t("invite.acceptFailed"));
    }
    finally { setBusy(false); }
  }

  return (
    <main className="auth-page"><Brand /><LanguageSwitcher className="auth-language" /><form className="auth-card" onSubmit={accept}>
      <p className="eyebrow">{t("invite.eyebrow")}</p><h1>{t("invite.title")}</h1>
      <p>{t("invite.local.body")}</p>
      <label>{t("auth.email")}<input type="email" autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} required /></label>
      <label>{t("setup.displayName")}<input value={displayName} onChange={e => setDisplayName(e.target.value)} /></label>
      <label>{t("auth.password")}<input type="password" autoComplete="new-password" value={password} onChange={e => setPassword(e.target.value)} required minLength={12} /></label>
      <p className="muted">{t("setup.passwordPolicy").replace("{n}", "12")}</p>
      {askCode && <label>{t("account.code")}<input autoComplete="one-time-code" autoFocus value={code} onChange={e => setCode(e.target.value)} required />
        <small>{t("account.codeOrRecovery")}</small></label>}
      <LicenseConsent accepted={accepted} onChange={setAccepted} />
      <button className="button" disabled={busy || !token || !accepted}>{busy ? t("invite.accepting") : t("invite.accept")}</button>
      {message && <p className="form-message" role="status">{message}</p>}
    </form></main>
  );
}

function FirebaseInvitationAcceptance() {
  const { t, language } = useLanguage();
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [token, setToken] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setToken(params.get("token") ?? "");
    if (!firebaseAuth) { setChecking(false); setMessage(t("invite.firebaseMissing")); return; }
    return onAuthStateChanged(firebaseAuth, async (currentUser) => {
      if (!currentUser) { setChecking(false); return; }
      try { await reload(currentUser); } catch {}
      setUser(currentUser); setChecking(false);
    });
  }, [t]);

  async function acceptInvitation() {
    const currentUser = firebaseAuth?.currentUser;
    if (!currentUser) { window.location.assign(`/login?redirect=${encodeURIComponent(window.location.pathname + window.location.search)}`); return; }
    if (!token) { setMessage(t("invite.tokenMissing")); return; }
    setBusy(true); setMessage("");
    try {
      await reload(currentUser);
      const refreshed = firebaseAuth?.currentUser;
      if (!refreshed) { window.location.assign("/login"); return; }
      if (!refreshed.emailVerified) { setMessage(t("invite.verifyRequired")); return; }
      const idToken = await refreshed.getIdToken(true);
      const response = await fetch(`${API_BASE}/auth/invitations/accept`, {
        method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${idToken}` }, body: JSON.stringify({ token, accepted_terms: accepted ? TERMS_VERSION : undefined }),
      });
      const body = await response.json().catch(() => null);
      if (!response.ok) throw new Error(refusalText(body, response.status));
      window.localStorage.removeItem("siraloom.case_id");
      window.localStorage.removeItem("siraloom.analysis_id");
      window.location.assign("/app/dashboard");
    } catch (error) { setMessage(error instanceof Error ? error.message : t("invite.acceptFailed")); }
    finally { setBusy(false); }
  }

  async function switchAccount() {
    const auth = firebaseAuth;
    if (!auth) return;
    setBusy(true);
    setMessage("");
    try {
      if (await attemptSignOut(() => signOut(auth))) window.location.reload();
      else setMessage(t("auth.signOutFailed"));
    } finally {
      setBusy(false);
    }
  }

  async function resendVerification() {
    const auth = firebaseAuth;
    const currentUser = auth?.currentUser;
    if (!auth) { setMessage(t("invite.firebaseMissing")); return; }
    if (!currentUser) { window.location.assign("/login"); return; }
    setBusy(true); setMessage("");
    try {
      auth.languageCode = language === "ar" ? "ar" : "en";
      await sendEmailVerification(currentUser);
      setMessage(t("invite.verificationSent"));
    } catch {
      setMessage(t("invite.resendFailed"));
    } finally {
      setBusy(false);
    }
  }

  if (checking) return <main className="loading">{t("invite.checking")}</main>;
  if (!firebaseConfigured) return <main className="auth-page"><Brand /><LanguageSwitcher className="auth-language" /><section className="auth-card"><h1>{t("invite.unavailable")}</h1><p>{t("invite.firebaseMissing")}</p></section></main>;

  return (
    <main className="auth-page"><Brand /><LanguageSwitcher className="auth-language" /><section className="auth-card">
      <p className="eyebrow">{t("invite.eyebrow")}</p><h1>{t("invite.title")}</h1>
      <p>{t("invite.description")}</p>
      {user ? <div className="configuration-notice"><strong>{user.displayName || user.email}</strong><br />{user.email}</div> : <a className="button" href={`/login?redirect=${encodeURIComponent(window.location.pathname + window.location.search)}`}>{t("invite.signIn")}</a>}
      {user && !user.emailVerified && <button className="button" onClick={() => void resendVerification()} disabled={busy}>{t("invite.resend")}</button>}
      {user && <LicenseConsent accepted={accepted} onChange={setAccepted} />}
      {user && <button className="button" onClick={acceptInvitation} disabled={busy || !token || !user.emailVerified || !accepted}>{busy ? t("invite.accepting") : t("invite.accept")}</button>}
      {message && <p className="form-message" role="status">{message}</p>}
      {user && <button type="button" className="text-button" onClick={() => void switchAccount()} disabled={busy}>{t("invite.switchAccount")}</button>}
    </section></main>
  );
}
