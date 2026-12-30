"use client";

import { useLive } from "../../../../lib/live";
import { refusalText } from "../../../../lib/server-text";
import { useEffect, useState } from "react";
import { getAccessToken } from "../../../../lib/auth-client";
import { API_BASE } from "../../../../lib/api-base";
import { uiLocale } from "../../../../lib/locale";
import { useLanguage } from "../../../../lib/i18n";
import { EmailSettings } from "../../../../components/email-settings";
import { LaboratoryPolicies } from "../../../../components/laboratory-policies";
import { LaboratoryLimits } from "../../../../components/laboratory-limits";
import { ValidationStudies } from "../../../../components/validation-studies";
import { IntegrationSettings } from "../../../../components/integration-settings";
import { LicenseUsage } from "../../../../components/license-mark";


const INVITATION_ROLES = ["lab_director", "clinical_geneticist", "reviewer", "bioinformatician", "lab_scientist", "read_only"] as const;
const ADMIN_ROLE = "organization_admin";

async function apiFetch(path: string, init: RequestInit = {}) {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { ...(init.headers ?? {}), ...(token ? { Authorization: `Bearer ${token}` } : {}), "Content-Type": "application/json" },
  });
  const text = await response.text();
  let body: any = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!response.ok) throw new Error(refusalText(body, response.status));
  return body;
}

const TABS = ["people", "interpretation", "limits", "validation", "files", "security", "reports", "connections", "about"] as const;
type Tab = (typeof TABS)[number];
const POLICY_TABS: Tab[] = ["interpretation", "files", "security", "reports"];
/** Links from other pages name one setting; this says in which part it is. */
const PLACE: Record<string, Tab> = { "report-identity": "reports", "lof-genes": "interpretation", "read-viewer": "files", "read-limits": "files", "sign-in-security": "security" };

export default function SettingsPage() {
  const [tab, setTab] = useState<Tab>("interpretation");
  useEffect(() => {
    const read = () => { const name = window.location.hash.slice(1); const found = PLACE[name] ?? TABS.find(x => x === name); if (found) setTab(found); };
    read(); window.addEventListener("hashchange", read); return () => window.removeEventListener("hashchange", read);
  }, []);
  const { t, label } = useLanguage();
  const [session, setSession] = useState<any>(null);
  const [health, setHealth] = useState<any>(null);
  const [members, setMembers] = useState<any[]>([]);
  const [message, setMessage] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<(typeof INVITATION_ROLES)[number]>("lab_scientist");
  const [inviteDays, setInviteDays] = useState(7);
  const [invitationLink, setInvitationLink] = useState("");
  const [inviting, setInviting] = useState(false);
  const [updatingMembershipId, setUpdatingMembershipId] = useState<string | null>(null);

  async function loadMembers() {
    const result = await apiFetch("/auth/memberships");
    setMembers(result.members ?? []);
  }

  useEffect(() => {
    Promise.all([apiFetch("/auth/session"), apiFetch("/health")])
      .then(async ([s, h]) => {
        setSession(s); setHealth(h);
        if (s?.role !== "organization_admin" && s?.role !== "lab_director") return;
        try {
          await loadMembers();
        } catch (error) {
          setMessage(error instanceof Error ? error.message : t("settings.membersLoadFailed"));
        }
      })
      .catch((e) => setMessage(e instanceof Error ? e.message : t("settings.unableToLoad")));
  }, [t]);

  const canManageMembers = session?.role === "organization_admin" || session?.role === "lab_director";
  const canAssignAdmin = session?.role === "organization_admin";
  const memberRoleOptions = canAssignAdmin ? [ADMIN_ROLE, ...INVITATION_ROLES] : [...INVITATION_ROLES];

  const succeeded = [t("settings.invitationCreated"), t("settings.membershipUpdated"), t("settings.invitationRevoked")].includes(message);
  const [invitations, setInvitations] = useState<Array<{ invitation_id: string; email: string; role: string; expires_at: string }>>([]);
  const [invitationsVersion, setInvitationsVersion] = useState(0);
  useEffect(() => { if (canManageMembers) apiFetch("/auth/invitations").then((rows) => setInvitations(Array.isArray(rows) ? rows : [])).catch(() => undefined); }, [canManageMembers, invitationsVersion]);
  useLive(() => { if (canManageMembers) { loadMembers().catch(() => undefined); setInvitationsVersion(n => n + 1); } }, 30);
  async function revokeInvitation(id: string) {
    try { await apiFetch(`/auth/invitations/${id}/revoke`, { method: "POST" }); setInvitationLink(""); setMessage(t("settings.invitationRevoked")); setInvitationsVersion((n) => n + 1); }
    catch (e) { setMessage(e instanceof Error ? e.message : t("settings.membershipFailed")); }
  }

  async function inviteMember() {
    setMessage(""); setInvitationLink("");
    if (!inviteEmail.trim()) { setMessage(t("settings.emailRequired")); return; }
    setInviting(true);
    try {
      const result = await apiFetch("/auth/invitations", { method: "POST", body: JSON.stringify({ email: inviteEmail.trim(), role: inviteRole, expires_in_days: inviteDays }) });
      const link = `${window.location.origin}/onboarding/invite?token=${encodeURIComponent(result.invitation_token)}`;
      setInvitationLink(link);
      setMessage(t("settings.invitationCreated"));
      setInvitationsVersion((n) => n + 1);
      setInviteEmail("");
      await loadMembers();
    } catch (e) { setMessage(e instanceof Error ? e.message : t("settings.invitationFailed")); }
    finally { setInviting(false); }
  }

  async function updateMember(membershipId: string, role: string, status: string) {
    const member = members.find((row) => row.membership_id === membershipId);
    const question = `${member?.email ?? member?.display_name ?? ""}: ${label(member?.role)} / ${label(member?.status)} → ${label(role)} / ${label(status)}\n${t("settings.confirmMemberChange")}`;
    if (!window.confirm(question)) return;
    setMessage(""); setUpdatingMembershipId(membershipId);
    try {
      await apiFetch(`/auth/memberships/${encodeURIComponent(membershipId)}`, {
        method: "PATCH",
        body: JSON.stringify({ role, status }),
      });
      await loadMembers();
      setMessage(t("settings.membershipUpdated"));
    } catch (e) {
      setMessage(e instanceof Error ? e.message : t("settings.membershipFailed"));
      try { await loadMembers(); } catch (refreshError) { setMessage(refreshError instanceof Error ? refreshError.message : t("settings.membersRefreshFailed")); }
    } finally { setUpdatingMembershipId(null); }
  }

  return (
    <div className="settings-page">
      <header className="page-heading"><div><h1>{t("settings.title")}</h1></div></header>
      {message && <div className={`notice ${succeeded ? "" : "error-notice"}`} role={succeeded ? "status" : "alert"}>{message}</div>}
      <nav className="case-tabs page-tabs" aria-label={t("settings.title")}>{TABS.filter(x => x !== "people" || canManageMembers).map(x => <a key={x} href={`#${x}`} className={tab === x ? "active" : ""} aria-current={tab === x ? "page" : undefined}>{t(`settings.tab.${x}` as never)}</a>)}</nav>

      {canManageMembers && tab === "people" && <section className="panel settings-section">
        <div className="panel-head"><h2>{t("settings.labMembers")}</h2></div>
        <LicenseUsage version={`${invitationsVersion} ${members.map((m) => m.status).join()}`} />
        {members.length === 0 ? <p className="muted">{t("settings.noMembers")}</p> : <table className="sl-table">
          <thead><tr><th>{t("caseAccess.member")}</th><th>{t("settings.memberRole")}</th><th>{t("settings.memberStatus")}</th></tr></thead>
          <tbody>{members.map((member) => {
            const isSelf = member.user_id === session?.user_id;
            const isProtectedAdmin = member.role === ADMIN_ROLE && !canAssignAdmin;
            const updating = updatingMembershipId === member.membership_id;
            return <tr key={member.membership_id}>
              <td><strong>{member.display_name || member.email || "—"}</strong>{isSelf && <span className="muted"> · {t("settings.you")}</span>}{member.display_name && member.email && <small className="muted" style={{ display: "block" }}>{member.email}</small>}</td>
              <td>{isProtectedAdmin ? label(member.role) : <select className="compact-select" aria-label={t("settings.memberRole")} value={member.role} disabled={updating || isSelf} title={isSelf ? t("settings.ownRole") : undefined} onChange={(e) => updateMember(member.membership_id, e.target.value, member.status)}>{memberRoleOptions.map((role) => <option key={role} value={role}>{label(role)}</option>)}</select>}</td>
              <td>{isProtectedAdmin ? label(member.status) : <select className="compact-select" aria-label={t("settings.memberStatus")} value={member.status} disabled={updating || isSelf} onChange={(e) => updateMember(member.membership_id, member.role, e.target.value)}><option value="ACTIVE">{label("ACTIVE")}</option><option value="SUSPENDED">{label("SUSPENDED")}</option><option value="REVOKED">{label("REVOKED")}</option></select>}</td>
            </tr>;
          })}</tbody>
        </table>}
        <h3 className="settings-subhead">{t("settings.inviteStaff")}</h3>
        <div className="settings-invite">
          <label>{t("settings.email")}<input value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} type="email" placeholder="staff@laboratory.org" /></label>
          <label>{t("settings.memberRole")}<select value={inviteRole} onChange={(e) => setInviteRole(e.target.value as (typeof INVITATION_ROLES)[number])}>{INVITATION_ROLES.map((role) => <option key={role} value={role}>{label(role)}</option>)}</select></label>
          <label>{t("settings.expiresIn")}<select value={inviteDays} onChange={(e) => setInviteDays(Number(e.target.value))}><option value={1}>1 {t("settings.day")}</option><option value={7}>7 {t("settings.days")}</option><option value={14}>14 {t("settings.days")}</option><option value={30}>30 {t("settings.days")}</option></select></label>
          <button type="button" className="primary" onClick={inviteMember} disabled={inviting}>{inviting ? t("settings.creating") : t("settings.createInvitation")}</button>
        </div>
        {invitations.length > 0 && <><h3 className="settings-subhead">{t("settings.pendingInvitations")}</h3><table className="sl-table"><tbody>{invitations.map((row) => <tr key={row.invitation_id}><td>{row.email}</td><td>{label(row.role)}</td><td>{t("settings.validUntil")} {new Date(row.expires_at).toLocaleDateString(uiLocale())}</td><td><button type="button" className="secondary small" onClick={() => void revokeInvitation(row.invitation_id)}>{t("caseAccess.revoke")}</button></td></tr>)}</tbody></table></>}
        {invitationLink && <div className="notice"><strong>{t("settings.invitationLink")}</strong><code style={{ display: "block", marginTop: 8, overflowWrap: "anywhere" }}>{invitationLink}</code><p className="muted">{t("settings.invitationLinkNote")}</p></div>}
      </section>}

      {tab === "connections" && ["lab_director", "platform_admin", "organization_admin", "bioinformatician"].includes(session?.role ?? "") && <EmailSettings />}
      {session && POLICY_TABS.includes(tab) && !["lab_director", "platform_admin"].includes(session.role) && <div className="notice">{t("policies.directorOnly")}</div>}
      {session && tab === "limits" && <LaboratoryLimits apiFetch={apiFetch} canEdit={session.role === "lab_director" || session.role === "platform_admin"} />}
      {session && tab === "validation" && <ValidationStudies apiFetch={apiFetch}
        canApprove={session.role === "lab_director" || session.role === "platform_admin"}
        canWrite={["lab_director", "platform_admin", "lab_scientist", "bioinformatician"].includes(session.role)} />}
      {session && <div hidden={!POLICY_TABS.includes(tab)}><LaboratoryPolicies group={tab} apiFetch={apiFetch} canEdit={session.role === "lab_director" || session.role === "platform_admin"} /></div>}
      {session && tab === "connections" && <IntegrationSettings apiFetch={apiFetch} canEdit={["lab_director", "organization_admin", "platform_admin"].includes(session.role)} canApprove={["lab_director", "platform_admin"].includes(session.role)} />}

      <div className="settings-meta" hidden={tab !== "about"}>
        <section className="panel">
          <h2>{t("settings.currentSession")}</h2>
          {session ? <div className="context-list">
            <div className="keyline"><span>{t("settings.email")}</span><strong>{session.email ?? "—"}</strong></div>
            <div className="keyline"><span>{t("settings.role")}</span><strong>{label(session.role)}</strong></div>
            <div className="keyline"><span>{t("settings.organization")}</span><code>{session.organization_id}</code></div>
            {session.entitlement?.plan && <div className="keyline"><span>{t("settings.entitlement")}</span><strong>{session.entitlement.plan} · {session.entitlement?.status ?? "—"}</strong></div>}
          </div> : <p className="muted">{t("settings.loadingSession")}</p>}
        </section>
        <section className="panel"><h2>{t("settings.backendConnection")}</h2>{session?.program_version && <div className="keyline"><span>{t("settings.programVersion")}</span><strong>SIRALOOM {session.program_version}</strong></div>}<div className="keyline"><span>{t("settings.api")}</span><code>{API_BASE}</code></div><div className="keyline"><span>{t("settings.health")}</span><strong>{health?.status ? label(health.status) : t("settings.checking")}</strong></div></section>
      </div>
    </div>
  );
}
