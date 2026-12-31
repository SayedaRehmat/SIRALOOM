"use client";
import { useEffect, useRef, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { LicenseUsage } from "./license-mark";

type License = { status: string; enforcement: string; licensee?: string | null; valid_until?: string | null; license_id?: string | null; machine_code?: string | null; installation_id?: string | null };

/** What the seller needs, what is in force, and the new license file: a laboratory needs no command line for it. */
export function LicensePanel({ canInstall }: { canInstall: boolean }) {
  const { t, label } = useLanguage();
  const [license, setLicense] = useState<License | null>(null);
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const chosen = useRef<HTMLInputElement>(null);
  useEffect(() => { apiJson("/platform/license").then(setLicense).catch(() => undefined); }, [version]);

  const install = async (file: File | undefined) => {
    if (!file) return;
    setBusy(true); setMessage(null);
    try {
      let document: unknown = null;
      try { document = file.size < 20_000 ? JSON.parse(await file.text()) : null; } catch { /* no JSON: said below */ }
      if (!document || typeof document !== "object" || Array.isArray(document)) throw new Error(t("license.notAFile"));
      await apiJson("/platform/license", { method: "POST", body: JSON.stringify(document) });
      setMessage({ text: t("license.installed"), ok: true });
      setVersion(n => n + 1);
    } catch (e) { setMessage({ text: e instanceof Error ? e.message : String(e), ok: false }); }
    finally { setBusy(false); if (chosen.current) chosen.current.value = ""; }
  };

  if (!license) return null;
  const row = (name: string, value?: string | null, code = false) => <div className="keyline"><span>{name}</span>{code ? <code dir="ltr">{value || "—"}</code> : <strong><bdi>{value || "—"}</bdi></strong>}</div>;
  return <section className="panel">
    <h2>{t("license.title")}</h2>
    {message && <p className={`notice ${message.ok ? "" : "error-notice"}`} role={message.ok ? "status" : "alert"}>{message.text}</p>}
    {row(t("license.state"), label(license.status))}
    {row(t("license.for"), license.licensee)}
    {row(t("license.until"), license.valid_until?.slice(0, 10))}
    {row(t("license.installationId"), license.installation_id, true)}
    {row(t("license.machineCode"), license.machine_code, true)}
    <LicenseUsage version={version} />
    <p className="muted">{t("license.sendBoth")}</p>
    {canInstall && <><input ref={chosen} type="file" accept=".json,application/json" hidden aria-label={t("license.install")} onChange={e => void install(e.target.files?.[0])} />
      <button type="button" className="primary" disabled={busy} onClick={() => chosen.current?.click()}>{busy ? t("license.installing") : t("license.install")}</button></>}
  </section>;
}
