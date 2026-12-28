"use client";
import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { useLive } from "../lib/live";
import { uiLocale } from "../lib/locale";

type Root = { label: string; path?: string | null; disk?: number | null; free_bytes?: number | null; used_bytes?: number | null; total_bytes?: number | null; writable?: boolean };
type Space = { measured_at?: string; laboratory_files_bytes?: number | null; capacity_preflight_enabled?: boolean; roots?: Root[]; issues?: Array<{ code: string; message: string; storage?: string }> };

const size = (value?: number | null) => {
  if (value == null) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"]; let n = value, i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
  return `${n >= 100 || i === 0 ? Math.round(n) : n.toFixed(n >= 10 ? 1 : 2)} ${units[i]}`;
};

/** The laboratory's own disks, measured on its server. Folders on one disk share its space, so a disk is shown once. */
export function StorageSpace({ action }: { action?: React.ReactNode }) {
  const { t, label: pretty, say } = useLanguage();
  const [space, setSpace] = useState<Space | null>(null);
  const [failed, setFailed] = useState(false);
  const read = () => apiJson("/storage/capacity").then(s => { setSpace(s); setFailed(false); }).catch(() => setFailed(true));
  useEffect(() => { void read(); }, []);
  useLive(read, 10);
  const disks = new Map<string, Root[]>();
  for (const root of space?.roots ?? []) { const key = root.disk == null ? root.label : String(root.disk); disks.set(key, [...(disks.get(key) ?? []), root]); }
  return (
    <section className="panel storage-space">
      <div className="panel-head"><h2>{t("storage.title")}</h2>{action}</div>
      {failed && <p className="notice error-notice" role="status">{t(space ? "storage.oldReading" : "dashboard.capacityUnavailable")}</p>}
      {space && <>
        <p className="muted">{t("storage.noQuota")} {t(space.capacity_preflight_enabled ? "storage.checkOn" : "storage.checkOff")}</p>
        <div className="storage-disks">{[...disks.entries()].map(([key, roots]) => {
          const disk = roots[0], free = disk.free_bytes, used = disk.used_bytes;
          const full = free != null && used != null && used + free > 0 ? Math.round(used / (used + free) * 100) : null;
          return <article key={key}>
            <strong>{roots.map(r => pretty(r.label)).join(" · ")}</strong>
            {full != null && <meter min={0} max={100} high={90} value={full} aria-label={t("storage.usedShare")} />}
            <p><b>{size(free)}</b> {t("storage.freeOf")} {size(disk.total_bytes)}{full != null && ` · ${full}% ${t("storage.usedShare")}`}</p>
            {full != null && full >= 90 && <p className="candidate-check" role="note">⚠ {t("storage.almostFull")}</p>}
            {roots.length > 1 && <small>{t("storage.sameDisk")}</small>}
            {roots.some(r => r.writable === false) && <small>{t("dashboard.storageNotWritable")}</small>}
          </article>; })}</div>
        {space.laboratory_files_bytes != null && <p>{t("storage.yourFiles")}: <b>{size(space.laboratory_files_bytes)}</b></p>}
        {(space.issues ?? []).map((issue, i) => <p className="notice error-notice" key={i}>{issue.storage ? `${pretty(issue.storage)}: ` : ""}{say(issue.message)}</p>)}
        {space.measured_at && <small className="muted">{t("storage.measured")} {new Date(space.measured_at).toLocaleTimeString(uiLocale())}. {t("storage.renewed")}</small>}
      </>}
    </section>
  );
}
