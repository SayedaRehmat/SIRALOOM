"use client";

import { FarNotice } from "./far-notice";
import { SlowNotice } from "./slow-notice";
import { useSessionSecurity } from "./signing-password";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ReactNode, useEffect, useState } from "react";
import { showActiveTab } from "../lib/show-active-tab";
import { currentSessionUser, signOutSession, subscribeSession, type SessionUser } from "../lib/auth-client";
import { useLanguage } from "../lib/i18n";
import { LAB_OPERATIONS_ROLES, useMyRole } from "../lib/my-role";
import { apiBase } from "../lib/session";
import { canShowProtectedContent, verifyBackendSession } from "../lib/backend-session.mjs";
import { syncWorkspaceContext, workspaceIdentityKey } from "../lib/workspace-context.mjs";
import { repeatReadsAfterNetworkBreak } from "../lib/network-retry";
import { Brand } from "./brand";
import { CaseBar } from "./case-bar";
import { LanguageSwitcher } from "./language-switcher";
import { LicenseMark, LicenseNotice } from "./license-mark";

export function AppShell({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [backendSession, setBackendSession] = useState<"CHECKING" | "ACTIVE" | "UNAVAILABLE" | "RESTRICTED">("CHECKING");
  const [sessionRetry, setSessionRetry] = useState(0);
  const [authUid, setAuthUid] = useState<string | null>(null);
  const [signOutError, setSignOutError] = useState(false);
  // The account whose page is open. Coming back from another browser tab, or a short outage, hides the page
  // until access is confirmed again; taking it away would erase everything typed in it.
  const [openFor, setOpenFor] = useState<string | null>(null);
  const pathname = usePathname();
  const { t, language } = useLanguage();
  if (typeof window !== "undefined") repeatReadsAfterNetworkBreak(() => t("common.serverNotReached"));
  const role = useMyRole(Boolean(openFor));
  const isActive = (href: string) => pathname === href || pathname.startsWith(`${href}/`);

  useEffect(() => {
    let mounted = true;
    let validationInProgress = false;

    const validateSession = async (user: SessionUser, maskContent = false) => {
      if (validationInProgress) return;
      validationInProgress = true;
      if (maskContent) setBackendSession("CHECKING");
      try {
        const token = await user.getIdToken();
        const result = await verifyBackendSession(token, { apiBase });
        const latest = await currentSessionUser();
        if (!mounted || latest?.uid !== user.uid) return;
        if (result === "RESTRICTED") {
          setBackendSession("RESTRICTED");
          await signOutSession().catch(() => undefined);
          window.location.assign("/login?access=restricted");
          return;
        }
        setBackendSession(result);
        if (result === "ACTIVE") setOpenFor(user.uid);
      } catch {
        if (mounted) setBackendSession("UNAVAILABLE");
      } finally {
        validationInProgress = false;
        if (mounted) setReady(true);
      }
    };

    const unsubscribe = subscribeSession((user) => {
      try {
        syncWorkspaceContext(window.localStorage, user?.uid ?? null);
      } catch {
        // Authentication and protected routing must work if browser storage is disabled.
      }
      setAuthUid(user?.uid ?? null);
      setSignedIn(Boolean(user));
      setBackendSession("CHECKING");
      setReady(false);
      if (!user?.emailVerified) setOpenFor(null);
      if (!user) {
        setBackendSession("RESTRICTED");
        setReady(true);
        window.location.assign(`/login?redirect=${encodeURIComponent(window.location.pathname + window.location.search + window.location.hash)}`);
      } else if (!user.emailVerified) {
        setBackendSession("RESTRICTED");
        setReady(true);
        window.location.assign("/onboarding");
      } else {
        void validateSession(user, true);
      }
    });

    const revalidate = async (mask: boolean) => {
      const user = await currentSessionUser();
      if (document.visibilityState === "visible" && user?.emailVerified) void validateSession(user, mask);
    };
    const refreshWhenVisible = () => { void revalidate(true); };
    document.addEventListener("visibilitychange", refreshWhenVisible);
    const interval = window.setInterval(() => { void revalidate(false); }, 60_000);

    return () => {
      mounted = false;
      unsubscribe();
      document.removeEventListener("visibilitychange", refreshWhenVisible);
      window.clearInterval(interval);
    };
  }, [sessionRetry]);

  // The laboratory asks for a second sign-in step and this account has none yet: nothing else works before that.
  const [security] = useSessionSecurity();
  useEffect(() => {
    if (security?.second_factor_setup_required && window.location.pathname !== "/app/account") window.location.assign("/app/account");
  }, [security]);

  useEffect(() => { showActiveTab(".app-nav-links"); }, [pathname, backendSession, role]);   // the role adds entries before the open one

  // After an outage the page comes back by itself; nobody has to press the button.
  useEffect(() => {
    if (backendSession !== "UNAVAILABLE") return;
    const timer = window.setTimeout(() => setSessionRetry((attempt) => attempt + 1), 10_000);
    return () => window.clearTimeout(timer);
  }, [backendSession, sessionRetry]);

  async function handleSignOut() {
    setSignOutError(false);
    try {
      await signOutSession();
    } catch {
      setSignOutError(true);
    }
  }

  const keep = openFor !== null && openFor === authUid && signedIn && backendSession !== "RESTRICTED";
  const covered = keep && (!ready || backendSession !== "ACTIVE");
  if (!ready && !keep) return <main className="loading">{t("session.checking")}</main>;
  const unavailable = (
      <main className="loading" role="alert">
        <p>{t("session.unavailable")}</p>
        <button className="button" onClick={() => {
          setReady(false);
          setBackendSession("CHECKING");
          setSessionRetry((attempt) => attempt + 1);
        }}>{t("session.retry")}</button>
      </main>
  );
  if (backendSession === "UNAVAILABLE" && !keep) return unavailable;
  if (!keep && !canShowProtectedContent({ firebaseConfigured: true, signedIn, backendSession })) return null;

  return (
    <>
    {covered && <div style={{ position: "fixed", inset: 0, zIndex: 1000, overflow: "auto" }}>{backendSession === "UNAVAILABLE" ? unavailable : null}</div>}
    <div className="app-frame siraloom-workspace" style={covered ? { visibility: "hidden" } : undefined} aria-hidden={covered || undefined}>
      <aside className="app-nav">
        <div className="app-nav-brand">
          <Brand href="/app/dashboard" />
        </div>
        <nav className="app-nav-links" aria-label={t("app.workspace")}>
          <span className="nav-label">{t("navGroups.work")}</span>
          {([["/app/dashboard","nav.dashboard"],["/app/cases","nav.cases"],["/app/waiting/review","nav.reviewQueue"],["/app/waiting/reports","nav.reports"],["/app/reanalysis","nav.reanalysis"]] as const).map(([href,key]) => <Link key={href} href={href} onClick={() => window.dispatchEvent(new CustomEvent("siraloom:menu", { detail: href }))} className={isActive(href) ? "active" : undefined} aria-current={isActive(href) ? "page" : undefined}>{t(key)}</Link>)}
          <span className="nav-label">{t("navGroups.laboratory")}</span>
          {([["/app/panels","nav.panels"],["/app/assays","nav.assays"],["/app/resources","nav.resources"],["/app/specifications","nav.specifications"],["/app/known-patients","nav.knownPatients"],["/app/operations","nav.operations"],["/app/audit","nav.audit"],["/app/erasures","nav.erasures"],["/app/settings","nav.settings"]] as const).filter(([href]) => href !== "/app/erasures" || ["platform_admin", "organization_admin", "lab_director"].includes(role ?? "")).filter(([href]) => href !== "/app/operations" || !role || LAB_OPERATIONS_ROLES.includes(role)).map(([href,key]) => <Link key={href} href={href} className={isActive(href) ? "active" : undefined} aria-current={isActive(href) ? "page" : undefined}>{t(key)}</Link>)}
        </nav>
        <div className="app-nav-footer">
          <LanguageSwitcher className="workspace-language-switcher" />
          {signOutError && <p role="alert">{t("nav.signOutFailed")}</p>}
          <Link href="/app/account" className={isActive("/app/account") ? "text-button active" : "text-button"}>{t("account.title")}</Link>
          <a className="text-button" href={`/manual/${language}.html`} target="_blank" rel="noreferrer">{t("nav.manual")}</a>
          <button className="text-button" onClick={handleSignOut}>{t("nav.signOut")}</button>
          <LicenseMark active={backendSession === "ACTIVE"} />
        </div>
      </aside>
      <main className="app-content">
        <div key={workspaceIdentityKey(authUid)}><SlowNotice /><FarNotice /><LicenseNotice active={backendSession === "ACTIVE"} /><CaseBar />{children}</div>
      </main>
    </div>
    </>
  );
}
