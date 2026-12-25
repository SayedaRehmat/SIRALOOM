"use client";

// Import a VCF that already sits on the laboratory's storage (sequencer / secondary-analysis
// output share) instead of uploading it through the browser. The server lists only folders
// under the roots the installation configured (LAB_IMPORT_ROOTS) and reads the file in place.

import { useState } from "react";
import { useLanguage } from "../lib/i18n";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;
type Entry = { name: string; path: string; type: "directory" | "file"; size_bytes?: number };

function size(bytes?: number) {
  if (bytes == null) return "";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes; let unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return `${value.toFixed(unit ? 1 : 0)} ${units[unit]}`;
}

export function LabStorageImport({ apiFetch, caseId, fields, disabled, onImported }: {
  apiFetch: ApiFetch;
  caseId: string;
  fields: { specimen_id?: string; genome_build?: string };
  disabled?: boolean;
  onImported: (result: any, filename: string) => void | Promise<void>;
}) {
  const { t } = useLanguage();
  const [open, setOpen] = useState(false);
  const [roots, setRoots] = useState<string[]>([]);
  const [path, setPath] = useState<string | null>(null);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const browse = async (target: string | null) => {
    setMessage("");
    try {
      const listing = await apiFetch(`/lab-storage${target ? `?path=${encodeURIComponent(target)}` : ""}`);
      setRoots(listing.roots ?? []);
      setPath(listing.path ?? null);
      setEntries(listing.entries ?? []);
      if (!target && !(listing.roots ?? []).length) setMessage(t("labImport.notConfigured"));
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  };

  const importFile = async (entry: Entry) => {
    setBusy(true); setMessage(t("labImport.importing"));
    try {
      const result = await apiFetch(`/cases/${caseId}/artifacts/import`, {
        method: "POST",
        body: JSON.stringify({ path: entry.path, ...fields }),
      });
      setMessage("");
      await onImported(result, entry.name);
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };

  if (!open) {
    return <button type="button" className="secondary" disabled={disabled} onClick={() => { setOpen(true); void browse(null); }}>{t("labImport.open")}</button>;
  }
  const parent = path && !roots.includes(path) ? path.replace(/\/[^/]+\/?$/, "") || null : null;
  return (
    <section className="panel lab-storage-import">
      <div className="panel-head"><h3>{t("labImport.title")}</h3>
        <button type="button" className="secondary small" onClick={() => setOpen(false)}>{t("labImport.close")}</button></div>
      <p className="muted">{t("labImport.help")}</p>
      {message && <p className="notice" role="status">{message}</p>}
      {path === null ? (
        <ul className="lab-storage-list">{roots.map((root) => (
          <li key={root}><button type="button" className="link" onClick={() => void browse(root)}>{root}</button></li>
        ))}</ul>
      ) : (
        <>
          <p><strong>{path}</strong>{" "}
            <button type="button" className="secondary small" onClick={() => void browse(parent)}>{t("labImport.up")}</button></p>
          {entries.length === 0 && <p className="muted">{t("labImport.empty")}</p>}
          <ul className="lab-storage-list">{entries.map((entry) => (
            <li key={entry.path}>
              {entry.type === "directory"
                ? <button type="button" className="link" onClick={() => void browse(entry.path)}>{entry.name}/</button>
                : <>
                    <span>{entry.name} · {size(entry.size_bytes)}</span>{" "}
                    <button type="button" className="primary small" disabled={busy || disabled} onClick={() => void importFile(entry)}>{t("labImport.import")}</button>
                  </>}
            </li>
          ))}</ul>
        </>
      )}
    </section>
  );
}
