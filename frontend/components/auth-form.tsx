"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { createUserWithEmailAndPassword, sendEmailVerification, sendPasswordResetEmail, signInWithEmailAndPassword, signInWithPopup } from "firebase/auth";
import { firebaseAuth, firebaseConfigured, googleProvider } from "../lib/firebase";
import { authErrorMessageKey } from "../lib/auth-errors.mjs";
import { resolveSessionDestination } from "../lib/session";
import { safeRedirectPath } from "../lib/safe-redirect.mjs";
import { useLanguage } from "../lib/i18n";
import { identityProvider, loadPlatform, localSignIn, oidcSignIn, SecondStepNeeded, type IdentityProvider } from "../lib/auth-client";

/** The public website without a server behind it: nobody can sign in here. */
function WebsiteOnly() {
  const { t } = useLanguage();
  return <div className="auth-card"><h1>{t("website.signInTitle")}</h1><p>{t("website.signInBody")}</p>
    <Link className="button primary" style={{ justifyContent: "center", textAlign: "center" }} href="/get-siraloom">{t("website.askTrial")}</Link></div>;
}

export function AuthForm({ mode, trial = true }: { mode: "login" | "signup"; trial?: boolean }) {
  const [provider, setProvider] = useState<IdentityProvider | null>(null);
  const websiteOnly = process.env.NEXT_PUBLIC_SIRALOOM_WEBSITE_ONLY === "1";
  useEffect(() => {
    if (websiteOnly) return;
    identityProvider().then(setProvider).catch(() => setProvider("firebase"));
    loadPlatform().then((platform) => {
      if (platform.setup_required && platform.identity.provider === "local") window.location.assign("/setup");
    }).catch(() => undefined);
  }, [websiteOnly]);
  if (websiteOnly) return <WebsiteOnly />;
  if (provider === null) return <div className="auth-card"><p>…</p></div>;
  if (provider === "local") return <LocalAuthForm />;
  if (provider === "oidc") return <OidcAuthForm />;
  return <FirebaseAuthForm mode={mode} trial={trial} />;
}

function useAccessStateMessage(setMessage: (value: string) => void) {
  const { t } = useLanguage();
  useEffect(() => {
    const accessState = new URLSearchParams(window.location.search).get("access");
    if (accessState === "restricted") setMessage(t("auth.accessRestricted"));
    else if (accessState === "unavailable") setMessage(t("auth.sessionUnavailable"));
  }, [t, setMessage]);
}

async function continueAfterSignIn(token: string | null) {
  const redirectPath = safeRedirectPath(new URLSearchParams(window.location.search).get("redirect"));
  if (!token) { window.location.assign("/login?access=unavailable"); return; }
  const destination = await resolveSessionDestination(token, "/login?access=restricted", redirectPath ?? "/app/dashboard");
  window.location.assign(destination);
}

function LocalAuthForm() {
  const { t, say } = useLanguage();
  const [code, setCode] = useState("");
  const [askCode, setAskCode] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useAccessStateMessage(setMessage);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setMessage("");
    try {
      await localSignIn(email.trim(), password, code.trim());
      const { getAccessToken } = await import("../lib/auth-client");
      await continueAfterSignIn(await getAccessToken());
    } catch (error) {
      if (error instanceof SecondStepNeeded) { setAskCode(true); setCode(""); }
      setMessage(error instanceof Error ? say(error.message) : t("auth.failed"));
    } finally { setBusy(false); }
  };

  return (
    <form className="auth-card" onSubmit={submit}>
      <p className="eyebrow">{t("auth.secure")}</p>
      <h1>{t("auth.login.title")}</h1>
      <p>{t("auth.local.body")}</p>
      <label>{t("auth.email")}<input type="email" autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} required /></label>
      <label>{t("auth.password")}<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} required /></label>
      {askCode && <label>{t("account.code")}<input autoComplete="one-time-code" autoFocus value={code} onChange={e => setCode(e.target.value)} required />
        <small>{t("account.codeOrRecovery")}</small></label>}
      {message && <p className="form-message" role="status">{message}</p>}
      <button className="button" disabled={busy}>{busy ? t("auth.working") : t("auth.signIn")}</button>
      <p>{t("auth.local.help")}</p>
    </form>
  );
}

function OidcAuthForm() {
  const { t, say } = useLanguage();
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useAccessStateMessage(setMessage);
  const start = async () => {
    setBusy(true); setMessage("");
    try {
      await oidcSignIn(safeRedirectPath(new URLSearchParams(window.location.search).get("redirect")));
    } catch (error) {
      setMessage(error instanceof Error ? say(error.message) : t("auth.failed"));
      setBusy(false);
    }
  };
  return (
    <div className="auth-card">
      <p className="eyebrow">{t("auth.secure")}</p>
      <h1>{t("auth.login.title")}</h1>
      <p>{t("auth.oidc.body")}</p>
      {message && <p className="form-message" role="status">{message}</p>}
      <button className="button" onClick={start} disabled={busy}>{busy ? t("auth.working") : t("auth.oidc.signIn")}</button>
    </div>
  );
}

function FirebaseAuthForm({ mode, trial = true }: { mode: "login" | "signup"; trial?: boolean }) {
  const { t, language } = useLanguage();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const onboardingHref = trial ? "/onboarding?trial=1" : "/onboarding?trial=0";
  const requestedRedirect = () => safeRedirectPath(new URLSearchParams(window.location.search).get("redirect"));

  useEffect(() => {
    const accessState = new URLSearchParams(window.location.search).get("access");
    if (accessState === "restricted") setMessage(t("auth.accessRestricted"));
    else if (accessState === "unavailable") setMessage(t("auth.sessionUnavailable"));
  }, [t]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const auth = firebaseAuth;
    if (!auth) return setMessage(t("auth.firebaseMissing"));
    setBusy(true); setMessage("");
    try {
      if (mode === "signup") {
        const credential = await createUserWithEmailAndPassword(auth, email, password);
        auth.languageCode = language === "ar" ? "ar" : "en";
        await sendEmailVerification(credential.user);
        window.location.assign(onboardingHref);
      } else {
        const credential = await signInWithEmailAndPassword(auth, email, password);
        const redirectPath = requestedRedirect();
        if (!credential.user.emailVerified) { window.location.assign(redirectPath ?? "/onboarding"); return; }
        const token = await credential.user.getIdToken();
        const destination = await resolveSessionDestination(
          token,
          redirectPath ?? "/onboarding",
          redirectPath,
        );
        window.location.assign(destination);
      }
    } catch (error) {
      setMessage(t(authErrorMessageKey(error, mode)));
    } finally { setBusy(false); }
  };

  const continueWithGoogle = async () => {
    if (!firebaseAuth) return setMessage(t("auth.firebaseMissing"));
    setBusy(true); setMessage("");
    try {
      const credential = await signInWithPopup(firebaseAuth, googleProvider);
      const token = await credential.user.getIdToken();
      const redirectPath = requestedRedirect();
      const destination = await resolveSessionDestination(
        token,
        redirectPath ?? "/onboarding",
        redirectPath,
      );
      if (destination.startsWith("/login?access=")) {
        window.location.assign(destination);
        return;
      }
      window.location.assign(destination === "/onboarding" ? onboardingHref : destination);
    } catch (error) {
      setMessage(t(authErrorMessageKey(error, "google")));
    } finally { setBusy(false); }
  };

  const reset = async () => {
    const auth = firebaseAuth;
    if (!email.trim()) { setMessage(t("auth.enterEmail")); return; }
    if (!auth) { setMessage(t("auth.firebaseMissing")); return; }
    setBusy(true); setMessage("");
    try {
      auth.languageCode = language === "ar" ? "ar" : "en";
      await sendPasswordResetEmail(auth, email.trim());
      setMessage(t("auth.resetSent"));
    } catch (error) {
      setMessage(t(authErrorMessageKey(error, "reset")));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="auth-card" onSubmit={submit}>
      <p className="eyebrow">{t("auth.secure")}</p>
      <h1>{mode === "login" ? t("auth.login.title") : trial ? t("auth.signup.trialTitle") : t("auth.signup.orgTitle")}</h1>
      <p>{mode === "login" ? t("auth.login.body") : trial ? t("auth.signup.trialBody") : t("auth.signup.orgBody")}</p>
      <button type="button" className="button secondary" onClick={continueWithGoogle} disabled={busy || !firebaseConfigured}>{t("auth.google")}</button>
      <div className="divider" role="separator">{t("auth.or")}</div>
      <label>{t("auth.email")}<input type="email" autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} required /></label>
      <label>{t("auth.password")}<input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={8} value={password} onChange={e => setPassword(e.target.value)} required /></label>
      {message && <p className="form-message" role="status">{message}</p>}
      <button className="button" disabled={busy || !firebaseConfigured}>{busy ? t("auth.working") : mode === "login" ? t("auth.signIn") : trial ? t("auth.startTrial") : t("auth.createAccount")}</button>
      {mode === "login" ? <><button type="button" className="text-button" onClick={reset} disabled={busy}>{t("auth.resetPassword")}</button><p>{t("auth.newUser")} <Link href="/signup">{t("auth.startFreeTrial")}</Link></p></> : <p>{t("auth.haveAccount")} <Link href="/login">{t("auth.signIn")}</Link></p>}
    </form>
  );
}
