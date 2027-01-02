"use client";

import { useLive } from "../lib/live";
import { useCallback, useEffect, useState } from "react";
import { useLanguage } from "../lib/i18n";
import { uiLocale } from "../lib/locale";
import { savedMessage } from "../lib/settings-findings";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;
type Credential = { credential_id: string; name: string; key_prefix: string; created_at: string | null; last_used_at: string | null; revoked_at: string | null };
type Message = {
  message_id: string; direction: string; protocol: string; message_type: string; control_id: string; status: string;
  placer_order_number: string | null; error: string | null; attempts: number; created_at: string | null;
};

const sopValid = (sop: string, reason: string) => sop.trim().length > 0 && reason.trim().length >= 10;

const PROFILES = { WES_GRCh38_STANDARD: "workspace.profileWes38", WGS_GRCh38_STANDARD: "workspace.profileWgs38", WES_GRCh37_STANDARD: "workspace.profileWes37" } as const;

export function IntegrationSettings({ apiFetch, canEdit, canApprove }: { apiFetch: ApiFetch; canEdit: boolean; canApprove: boolean }) {
  const { t, label, say } = useLanguage();
  const [credentials, setCredentials] = useState<Credential[]>([]);
  const [onlyProblems, setOnlyProblems] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [policies, setPolicies] = useState<any[]>([]);
  const [notice, setNotice] = useState("");
  const [newKey, setNewKey] = useState("");
  const [keyName, setKeyName] = useState("");
  const [codes, setCodes] = useState<any[]>([]);
  const [codesSop, setCodesSop] = useState("");
  const [codesReason, setCodesReason] = useState("");
  const [delivery, setDelivery] = useState<Record<string, string>>({ format: "HL7V2_ORU", transport: "HTTPS", url: "", host: "", port: "", receiving_application: "", receiving_facility: "" });
  const [includePdf, setIncludePdf] = useState(true);
  const [tls, setTls] = useState(true);
  const [deliverySop, setDeliverySop] = useState("");
  const [deliveryReason, setDeliveryReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [newCode, setNewCode] = useState({ code: "", profile: "" });

  const load = useCallback(async () => {
    if (!canEdit) return;
    try {
      const [c, m, p, l] = await Promise.all([
        apiFetch("/integration/credentials"), apiFetch(`/integration/messages?limit=100${onlyProblems ? "&status=REJECTED,FAILED" : ""}`), apiFetch("/laboratory-policies"),
        apiFetch("/integration/connection").catch(() => null),
      ]);
      setConnection(l);
      setCredentials(c ?? []); setMessages(m ?? []); setPolicies(p ?? []);
    } catch (e) { setNotice(e instanceof Error ? e.message : t("integration.loadFailed")); }
  }, [apiFetch, canEdit, t, onlyProblems]);
  useEffect(() => { void load(); }, [load]);
  useLive(load, 20);

  const [connection, setConnection] = useState<any>(null);
  if (!canEdit) return null;
  const active = (key: string) => policies.find((p) => p.policy_key === key && p.status === "ACTIVE");
  const codesPolicy = active("ORDER_TEST_CODES");
  const deliveryPolicy = active("RESULT_DELIVERY");
  const when = (value: string | null) => (value ? new Date(value).toLocaleString(uiLocale()) : "—");

  async function run(action: () => Promise<void>): Promise<boolean> {
    setBusy(true); setNotice("");
    try { await action(); await load(); return true; }
    catch (e) { const text = e instanceof Error ? e.message : t("integration.actionFailed"); await load().catch(() => undefined); setNotice(text); return false; }
    finally { setBusy(false); }
  }
  const createKey = () => run(async () => {
    const created = await apiFetch("/integration/credentials", { method: "POST", body: JSON.stringify({ name: keyName.trim() }) });
    setNewKey(created.key); setKeyName("");
  });
  const revoke = (id: string) => run(async () => { await apiFetch(`/integration/credentials/${id}/revoke`, { method: "POST" }); });
  const retry = (id: string) => run(async () => { await apiFetch(`/integration/messages/${id}/retry`, { method: "POST" }); setNotice(t("integration.retryQueued")); });
  const savePolicy = (key: string, value: any, sop: string, reason: string) => run(async () => {
    const result = await apiFetch(`/laboratory-policies/${key}`, { method: "PUT", body: JSON.stringify({ value, sop_reference: sop.trim(), reason: reason.trim(), seen_version: active(key)?.version ?? 0 }) });
    setNotice(savedMessage(t("policies.saved"), result));
  });
  function addCode() {
    const start: any[] = codes.length ? codes : (codesPolicy?.value?.codes ?? []);
    setCodes([...start.filter((c) => c.code !== newCode.code.trim() || c.system), { code: newCode.code.trim(), system: "", resource_profile_id: newCode.profile }]);
    setNewCode({ code: "", profile: "" });
  }
  async function loadCodes(file: File | undefined) {
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const list = Array.isArray(parsed?.codes) ? parsed.codes : [];
      if (!list.length) { setNotice(t("settings.fileNotRead")); return; }
      setCodes(list);
      setNotice(t("integration.codesLoaded").replace("{count}", String(list.length)));
    } catch { setNotice(t("settings.fileNotRead")); }
  }
  function deliveryValue() {
    const value: Record<string, any> = { format: delivery.format, transport: delivery.transport, include_pdf: includePdf };
    if (delivery.receiving_application.trim()) value.receiving_application = delivery.receiving_application.trim();
    if (delivery.receiving_facility.trim()) value.receiving_facility = delivery.receiving_facility.trim();
    if (delivery.transport === "HTTPS") value.url = delivery.url.trim();
    else { value.host = delivery.host.trim(); value.port = Number(delivery.port); value.tls = tls; }
    return value;
  }
  const field = (key: string) => (e: { target: { value: string } }) => setDelivery((cur) => ({ ...cur, [key]: e.target.value }));

  return <section className="panel">
    <h2>{t("integration.title")}</h2>
    <p className="muted">{t("integration.intro")}</p>
    <div className="context-list">
      <div className="keyline"><span>HL7 v2 (OML^O21 / ORM^O01)</span><code>POST /api/v1/integration/hl7v2</code></div>
      <div className="keyline"><span>FHIR R4 (ServiceRequest bundle)</span><code>POST /api/v1/integration/fhir/orders</code></div>
    </div>
    {connection && <>
      <h3 className="settings-subhead">{t("integration.connection")}</h3>
      <div className="context-list">
        <div className="keyline"><span>{t("integration.line")}</span><span>{!connection.mllp.enabled ? t("integration.lineOff")
          : <>{t(connection.mllp.answers ? "integration.lineAnswers" : "integration.lineSilent")} <bdi>{connection.mllp.port}</bdi> · {t(connection.mllp.encrypted ? "integration.lineEncrypted" : "integration.linePlain")} · {t("integration.lineFrom")} <bdi>{connection.mllp.allowed_sources.join(", ") || "—"}</bdi>{!connection.mllp.key_valid && <strong> · {t("integration.lineKeyInvalid")}</strong>}</>}</span></div>
        <div className="keyline"><span>{t("integration.resultHosts")}</span><span>{connection.result_hosts.length ? <bdi>{connection.result_hosts.join(", ")}</bdi> : t("integration.resultHostsNone")}</span></div>
      </div>
    </>}
    {notice && <div className="toast" role="status"><span style={{ whiteSpace: "pre-line" }}>{notice}</span><button className="ghost" type="button" aria-label={t("review.dismiss")} onClick={() => setNotice("")}>×</button></div>}

    <h3 className="settings-subhead">{t("integration.keys")}</h3>
    {credentials.length > 0 && <table className="data-table"><thead><tr><th>{t("integration.keyName")}</th><th>{t("integration.keyPrefix")}</th><th>{t("integration.lastUsed")}</th><th>{t("integration.status")}</th><th /></tr></thead>
      <tbody>{credentials.map((c) => <tr key={c.credential_id}>
        <td>{c.name}</td><td><code>{c.key_prefix}…</code></td><td>{when(c.last_used_at)}</td>
        <td>{c.revoked_at ? label("REVOKED") : label("ACTIVE")}</td>
        <td>{!c.revoked_at && <button type="button" className="secondary" disabled={busy} onClick={() => { if (window.confirm(t("integration.confirmRevoke").replace("{name}", c.name))) void revoke(c.credential_id); }}>{t("integration.revoke")}</button>}</td>
      </tr>)}</tbody></table>}
    <div className="m10-form-grid">
      <label>{t("integration.keyName")}<input value={keyName} onChange={(e) => setKeyName(e.target.value)} maxLength={100} placeholder="Mirth Connect" /></label>
      <button type="button" className="primary" disabled={busy || !keyName.trim()} onClick={() => void createKey()}>{t("integration.createKey")}</button>
    </div>
    {newKey && <div className="notice"><strong>{t("integration.newKey")}</strong><code style={{ display: "block", marginTop: 8, overflowWrap: "anywhere" }}>{newKey}</code><p className="muted">{t("integration.newKeyNote")}</p></div>}

    <h3 className="settings-subhead">{t("integration.testCodes")}</h3>
    <p className="muted">{codesPolicy ? `v${codesPolicy.version} · ${codesPolicy.sop_reference} · ${(codesPolicy.value?.codes ?? []).map((c: any) => `${c.code} → ${c.resource_profile_id in PROFILES ? t(PROFILES[c.resource_profile_id as keyof typeof PROFILES]) : c.resource_profile_id}`).join(", ")}` : t("integration.testCodesNone")}</p>
    {!canApprove && <p className="muted">{t("integration.directorApproves")}</p>}
    <fieldset className="plain-fieldset" disabled={!canApprove}>
    <div className="m10-form-grid">
      <label>{t("integration.testCode")}<input value={newCode.code} onChange={(e) => setNewCode((v) => ({ ...v, code: e.target.value }))} placeholder="WES-TRIO" /></label>
      <label>{t("integration.testProfile")}<select value={newCode.profile} onChange={(e) => setNewCode((v) => ({ ...v, profile: e.target.value }))}><option value="">—</option>{Object.entries(PROFILES).map(([id, key]) => <option key={id} value={id}>{t(key)}</option>)}</select></label>
      <button type="button" className="secondary" disabled={!newCode.code.trim() || !newCode.profile} onClick={addCode}>{t("integration.addCode")}</button>
      {!codes.length && codesPolicy?.value?.codes?.length > 0 && <button type="button" className="secondary" onClick={() => setCodes([...codesPolicy!.value.codes])}>{t("integration.changeCodes")}</button>}
      {codes.length > 0 && <ul className="context-list">{codes.map((c: any, i: number) => <li key={`${c.system ?? ""}-${c.code}`} className="keyline"><span>{c.code} → {c.resource_profile_id in PROFILES ? t(PROFILES[c.resource_profile_id as keyof typeof PROFILES]) : c.resource_profile_id}</span>
        <button type="button" className="text-button" aria-label={`${t("integration.removeCode")}: ${c.code}`} onClick={() => setCodes(codes.filter((_, n) => n !== i))}>{t("integration.removeCode")}</button></li>)}</ul>}
      <label>{t("integration.testCodesFile")}<input type="file" accept="application/json" onChange={(e) => void loadCodes(e.target.files?.[0])} /></label>
      <label>{t("policies.sop")}<input value={codesSop} onChange={(e) => setCodesSop(e.target.value)} maxLength={200} placeholder="SOP-IT-001" /></label>
      <label>{t("policies.reason")}<input value={codesReason} onChange={(e) => setCodesReason(e.target.value)} maxLength={2000} /></label>
      <button type="button" className="primary" disabled={busy || !codes.length || !sopValid(codesSop, codesReason)}
        onClick={() => void savePolicy("ORDER_TEST_CODES", { codes }, codesSop, codesReason).then(ok => { if (ok) { setCodes([]); setCodesReason(""); } })}>{t("integration.approveCodes")}</button>
    </div>
    </fieldset>

    <h3 className="settings-subhead">{t("integration.delivery")}</h3>
    <p className="muted">{deliveryPolicy ? `v${deliveryPolicy.version} · ${deliveryPolicy.value?.format} · ${deliveryPolicy.value?.transport} · ${deliveryPolicy.value?.url ?? `${deliveryPolicy.value?.host}:${deliveryPolicy.value?.port}`}` : t("integration.deliveryNone")}</p>
    {!canApprove && <p className="muted">{t("integration.directorApproves")}</p>}
    <fieldset className="plain-fieldset" disabled={!canApprove}>
    <div className="m10-form-grid">
      <label>{t("integration.format")}<select value={delivery.format} onChange={field("format")}><option value="HL7V2_ORU">HL7 v2 ORU^R01</option><option value="FHIR_BUNDLE">FHIR R4 Genomics bundle</option></select></label>
      <label>{t("integration.transport")}<select value={delivery.transport} onChange={field("transport")}><option value="HTTPS">HTTPS</option>{delivery.format === "HL7V2_ORU" && <option value="MLLP">MLLP</option>}</select></label>
      {delivery.transport === "HTTPS"
        ? <label>{t("integration.url")}<input value={delivery.url} onChange={field("url")} placeholder="https://engine.example.org/siraloom/results" /></label>
        : <>
          <label>{t("integration.host")}<input value={delivery.host} onChange={field("host")} /></label>
          <label>{t("integration.port")}<input value={delivery.port} onChange={field("port")} inputMode="numeric" /></label>
          <label className="inline"><input type="checkbox" checked={tls} onChange={(e) => setTls(e.target.checked)} />TLS</label>
        </>}
      <label>{t("integration.receivingApp")}<input value={delivery.receiving_application} onChange={field("receiving_application")} maxLength={100} /></label>
      <label>{t("integration.receivingFacility")}<input value={delivery.receiving_facility} onChange={field("receiving_facility")} maxLength={100} /></label>
      <label className="inline"><input type="checkbox" checked={includePdf} onChange={(e) => setIncludePdf(e.target.checked)} />{t("integration.includePdf")}</label>
      <label>{t("policies.sop")}<input value={deliverySop} onChange={(e) => setDeliverySop(e.target.value)} maxLength={200} placeholder="SOP-IT-002" /></label>
      <label>{t("policies.reason")}<input value={deliveryReason} onChange={(e) => setDeliveryReason(e.target.value)} maxLength={2000} /></label>
      <button type="button" className="primary" disabled={busy || !sopValid(deliverySop, deliveryReason)}
        onClick={() => void savePolicy("RESULT_DELIVERY", deliveryValue(), deliverySop, deliveryReason).then(ok => { if (ok) setDeliveryReason(""); })}>{t("integration.approveDelivery")}</button>
    </div>
    </fieldset>

    <h3 className="settings-subhead">{t("integration.log")}</h3>
    <label className="inline"><input type="checkbox" checked={onlyProblems} onChange={(e) => setOnlyProblems(e.target.checked)} />{t("integration.onlyProblems")}</label>
    {messages.length === 0 ? <p className="muted">{t(onlyProblems ? "integration.noProblems" : "integration.logEmpty")}</p> :
      <table className="data-table"><thead><tr><th>{t("integration.time")}</th><th>{t("integration.direction")}</th><th>{t("integration.messageType")}</th><th>{t("integration.order")}</th><th>{t("integration.status")}</th><th>{t("integration.detail")}</th><th /></tr></thead>
        <tbody>{messages.map((m) => <tr key={m.message_id}>
          <td>{when(m.created_at)}</td>
          <td>{m.direction === "INBOUND" ? t("integration.inbound") : t("integration.outbound")}</td>
          <td>{m.message_type}<br /><code>{m.control_id}</code></td>
          <td>{m.placer_order_number ?? "—"}</td>
          <td><span className="badge">{label(m.status)}</span>{m.direction === "OUTBOUND" && <div className="muted">{t("integration.attempts")}: {m.attempts}</div>}</td>
          <td>{say(m.error ?? "")}</td>
          <td>{m.direction === "OUTBOUND" && m.status === "FAILED" && <button type="button" className="secondary" disabled={busy} onClick={() => void retry(m.message_id)}>{t("integration.retry")}</button>}</td>
        </tr>)}</tbody></table>}
  </section>;
}
