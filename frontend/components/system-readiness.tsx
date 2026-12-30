"use client";

import { useCallback, useEffect, useState } from "react";
import { useLanguage } from "../lib/i18n";
import { useLive } from "../lib/live";
import { uiLocale } from "../lib/locale";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;
type Check = { id: string; area: string; title: string; status: "PASS" | "WARN" | "FAIL"; detail: string; action: string };
type Readiness = { generated_at: string; status: "READY" | "READY_WITH_WARNINGS" | "NOT_READY"; counts: Record<string, number>; checks: Check[] };

const badge = { PASS: "success", WARN: "active", FAIL: "danger" } as const;
const overall = { READY: "success", READY_WITH_WARNINGS: "active", NOT_READY: "danger" } as const;

/** "Can we run patients today?" — every dependency of an analysis, with the fix for anything not ready. */
export function SystemReadiness({ apiFetch }: { apiFetch: ApiFetch }) {
  const { t, say } = useLanguage();
  const [report, setReport] = useState<Readiness | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPassing, setShowPassing] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    setError("");
    try { setReport(await apiFetch("/system/readiness")); }
    catch (exc) { setError(exc instanceof Error ? exc.message : String(exc)); }
    finally { setBusy(false); }
  }, [apiFetch]);
  useEffect(() => { void load(); }, [load]);
  useLive(load, 60);

  const visible = (report?.checks ?? []).filter((check) => showPassing || check.status !== "PASS");
  const areas = Array.from(new Set(visible.map((check) => check.area)));

  return (
    <section className="panel readiness-panel">
      <div className="section-heading">
        <div><h2>{t("readiness.title")}</h2><p className="muted">{t("readiness.intro")}</p></div>
        <button className="button secondary" onClick={() => void load()} disabled={busy}>{busy ? t("readiness.running") : t("readiness.run")}</button>
      </div>
      {error && <div className="notice danger" role="alert">{t("readiness.loadFailed")}: {error}</div>}
      {report && <>
        <div className="readiness-summary">
          <span className={`badge ${overall[report.status]}`}>{t(`readiness.status.${report.status}` as any)}</span>
          <span className="muted">{t("readiness.counts").replace("{pass}", String(report.counts.PASS ?? 0)).replace("{warn}", String(report.counts.WARN ?? 0)).replace("{fail}", String(report.counts.FAIL ?? 0))}</span>
          <span className="muted">{t("readiness.checkedAt")} {new Date(report.generated_at).toLocaleString(uiLocale())}</span>
          <label className="inline-check"><input type="checkbox" checked={showPassing} onChange={(e) => setShowPassing(e.target.checked)} /> {t("readiness.showPassing")}</label>
        </div>
        {!visible.length && <p className="muted">{t("readiness.allPass")}</p>}
        {areas.map((area) => (
          <div key={area} className="readiness-area">
            <h3>{say(area)}</h3>
            <ul className="readiness-list">
              {visible.filter((check) => check.area === area).map((check) => (
                <li key={check.id} className={`readiness-row ${check.status.toLowerCase()}`}>
                  <span className={`badge ${badge[check.status]}`}>{t(`readiness.check.${check.status}` as any)}</span>
                  <div>
                    <strong>{say(check.title)}</strong>
                    {String(check.detail??"").split("\n").map(line=><div className="muted" key={line}>{say(line)}</div>)}
                    {check.action && <div className="readiness-action">{t("readiness.fix")}: {say(check.action)}</div>}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </>}
    </section>
  );
}
