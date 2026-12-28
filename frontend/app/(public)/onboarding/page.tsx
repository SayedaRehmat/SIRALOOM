"use client";

import { refusalText } from "../../../lib/server-text";
import { useEffect, useState } from "react";
import { onAuthStateChanged, reload, sendEmailVerification, signOut, User } from "firebase/auth";
import { Brand } from "../../../components/brand";
import { LicenseConsent, TERMS_VERSION } from "../../../components/license-consent";
import { firebaseAuth, firebaseConfigured } from "../../../lib/firebase";
import { apiBase, resolveSessionDestination } from "../../../lib/session";
import { useLanguage } from "../../../lib/i18n";
import { attemptSignOut } from "../../../lib/signout.mjs";
import { currentSessionUser, identityProvider, signOutSession, type SessionUser } from "../../../lib/auth-client";

export default function Onboarding() {
  const { t, language } = useLanguage();
  const [isTrial, setIsTrial] = useState(true);
  const [user, setUser] = useState<User | SessionUser | null>(null);
  const [neutral, setNeutral] = useState(false);
  const [checking, setChecking] = useState(true);
  const [verified, setVerified] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setIsTrial(params.get("trial") !== "0" && params.get("mode") !== "organization");
    let unsubscribe: (() => void) | undefined;
    let cancelled = false;
    identityProvider().then(async (provider) => {
      if (cancelled) return;
      if (provider !== "firebase") {
        // Built-in and enterprise identities are verified by the installation itself;
        // they can only create the first laboratory (trials are a hosted feature).
        setNeutral(true); setIsTrial(false);
        const sessionUser = await currentSessionUser();
        if (!sessionUser) { window.location.assign("/login"); return; }
        setUser(sessionUser); setVerified(true); setChecking(false);
        return;
      }
      unsubscribe = firebaseOnboarding();
    }).catch(() => { setChecking(false); setMessage(t("onboarding.createFailed")); });
    return () => { cancelled = true; unsubscribe?.(); };
  }, [t]);

  const firebaseOnboarding = () => {
    if (!firebaseAuth) { setChecking(false); setMessage(t("onboarding.firebaseMissing")); return; }
    return onAuthStateChanged(firebaseAuth, async (currentUser) => {
      if (!currentUser) { window.location.assign("/login"); return; }
      setUser(currentUser);
      try { await reload(currentUser); } catch {}
      setVerified(Boolean(currentUser.emailVerified)); setChecking(false);
    });
  };

  const startNeutralWorkspace = async () => {
    const sessionUser = await currentSessionUser();
    if (!sessionUser) { window.location.assign("/login"); return; }
    setBusy(true); setMessage("");
    try {
      const token = await sessionUser.getIdToken();
      const response = await fetch(apiBase + "/auth/onboarding/organization", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + token }, body: JSON.stringify({ organization_name: name, accepted_terms: accepted ? TERMS_VERSION : undefined }) });
      if (response.ok) { window.location.assign("/app/dashboard"); return; }
      const responseBody = await response.json().catch(() => null);
      setMessage(responseBody?.detail ? refusalText(responseBody, response.status) : t("onboarding.createFailed"));
    } catch { setMessage(t("onboarding.createFailed")); }
    finally { setBusy(false); }
  };

  const startWorkspace = async () => {
    if (neutral) { await startNeutralWorkspace(); return; }
    const currentUser = firebaseAuth?.currentUser;
    if (!currentUser) { window.location.assign("/login"); return; }
    setBusy(true); setMessage("");
    try {
      await reload(currentUser);
      const refreshedUser = firebaseAuth?.currentUser;
      if (!refreshedUser) { window.location.assign("/login"); return; }
      if (!refreshedUser.emailVerified) { setVerified(false); setMessage(t("onboarding.notVerified")); return; }
      const token = await refreshedUser.getIdToken(true);
      const endpoint = isTrial ? "/auth/onboarding/trial" : "/auth/onboarding/organization";
      const body = JSON.stringify({ ...(isTrial ? { laboratory_name: name || undefined } : { organization_name: name }), accepted_terms: accepted ? TERMS_VERSION : undefined });
      const response = await fetch(apiBase + endpoint, { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + token }, body });
      if (response.ok) { window.location.assign("/app/dashboard"); return; }

      // A 409 means this Firebase identity is already provisioned. Do not blindly
      // redirect: confirm that the identity actually has a usable SIRALOOM session.
      // This prevents a failed second onboarding attempt from masquerading as success.
      if (response.status === 409) {
        const destination = await resolveSessionDestination(token, "/onboarding");
        if (destination === "/app/dashboard") { window.location.assign(destination); return; }
      }

      const responseBody = await response.json().catch(() => null);
      setMessage(responseBody?.detail ? refusalText(responseBody, response.status) : t("onboarding.createFailed"));
    } catch { setMessage(t("onboarding.createFailed")); }
    finally { setBusy(false); }
  };

  const refreshVerification = async () => {
    const currentUser = firebaseAuth?.currentUser;
    if (!currentUser) { window.location.assign("/login"); return; }
    setBusy(true); setMessage("");
    try {
      await reload(currentUser);
      const refreshedUser = firebaseAuth?.currentUser;
      const isVerified = Boolean(refreshedUser?.emailVerified);
      setVerified(isVerified);
      if (isVerified) { if (accepted) await startWorkspace(); }
      else setMessage(t("onboarding.notVerified"));
    } catch { setMessage(t("onboarding.verifyCheckFailed")); }
    finally { setBusy(false); }
  };

  const resendVerification = async () => {
    const auth = firebaseAuth;
    if (!auth) { setMessage(t("onboarding.firebaseMissing")); return; }
    const currentUser = auth.currentUser;
    if (!currentUser) { window.location.assign("/login"); return; }
    setBusy(true); setMessage("");
    try {
      auth.languageCode = language === "ar" ? "ar" : "en";
      await sendEmailVerification(currentUser);
      setMessage(t("onboarding.verifySent"));
    } catch {
      setMessage(t("onboarding.verifyFailed"));
    } finally {
      setBusy(false);
    }
  };

  const leaveOnboarding = async () => {
    if (neutral) { await signOutSession(); window.location.assign("/login"); return; }
    const auth = firebaseAuth;
    if (!auth) return;
    setBusy(true);
    setMessage("");
    try {
      if (await attemptSignOut(() => signOut(auth))) window.location.assign("/login");
      else setMessage(t("auth.signOutFailed"));
    } finally {
      setBusy(false);
    }
  };

  if (checking) return <main className="loading">{t("onboarding.checking")}</main>;

  if ((!neutral && !firebaseConfigured) || !user) return (
    <main className="auth-page">
      <Brand />
      <section className="auth-card">
        <p className="eyebrow">{t("onboarding.secure")}</p>
        <h1>{t("onboarding.accessRequired")}</h1>
        <p>{message || t("onboarding.signInFirst")}</p>
        <a className="button" href="/login">{t("onboarding.returnSignIn")}</a>
      </section>
    </main>
  );

  return (
    <main className="auth-page">
      <Brand />
      <section className="auth-card">
        <p className="eyebrow">{isTrial ? t("onboarding.trialEyebrow") : t("onboarding.orgEyebrow")}</p>
        <h1>{isTrial ? t("onboarding.trialTitle") : t("onboarding.orgTitle")}</h1>
        <p>{isTrial ? t("onboarding.trialBody") : t("onboarding.orgBody")}</p>
        <div className="configuration-notice"><strong>{user.displayName || user.email}</strong><br />{user.email}</div>
        {!isTrial && <label>{t("setup.organization")}<input value={name} onChange={e => setName(e.target.value)} disabled={busy} /></label>}
        {isTrial && <label>{t("onboarding.labName")} ({t("onboarding.optional")})<input value={name} onChange={e => setName(e.target.value)} disabled={busy} /></label>}
        <LicenseConsent accepted={accepted} onChange={setAccepted} laboratory />
        {!verified ? <><p>{t("onboarding.verifyBody")}</p><button className="button" onClick={refreshVerification} disabled={busy}>{busy ? t("onboarding.checking") : t("onboarding.verified")}</button><button type="button" className="text-button" onClick={() => void resendVerification()} disabled={busy}>{t("onboarding.resend")}</button></> : <button className="button" onClick={startWorkspace} disabled={busy || !accepted}>{busy ? t("onboarding.creating") : isTrial ? t("onboarding.create") : t("onboarding.createOrg")}</button>}
        {message && <p className="form-message" role="status">{message}</p>}
        <button type="button" className="text-button" onClick={() => void leaveOnboarding()} disabled={busy}>{t("onboarding.signOut")}</button>
      </section>
    </main>
  );
}
