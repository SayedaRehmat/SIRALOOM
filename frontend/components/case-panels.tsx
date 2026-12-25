"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Panel = { panel_id: string; name: string; version: string; gene_count?: number; green_gene_count?: number };

/** The gene panels of one case, chosen where the analysis is started. */
export function CasePanels({ caseId }: { caseId: string }) {
  const { t, say } = useLanguage();
  const [panels, setPanels] = useState<Panel[] | null>(null);
  const [used, setUsed] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    const [all, own] = await Promise.all([apiJson("/gene-panels"), apiJson(`/cases/${caseId}/gene-panels`)]);
    setPanels(all); setUsed((own.panels ?? []).map((p: { panel_id: string }) => p.panel_id));
  }, [caseId]);
  useEffect(() => { load().catch(e => setError(e instanceof Error ? e.message : String(e))); }, [load]);
  const change = async (id: string, use: boolean) => {
    setBusy(true); setError("");
    try {
      await apiJson(`/cases/${caseId}/gene-panels${use ? "" : `/${id}`}`, use ? { method: "POST", body: JSON.stringify({ panel_id: id }) } : { method: "DELETE" });
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };
  if (!panels && !error) return null;
  return <fieldset className="case-panels">
    <legend>{t("casePanels.title")}</legend>
    {panels?.length === 0 && <small>{t("casePanels.none")} <Link href="/app/panels">{t("nav.panels")}</Link></small>}
    {panels?.map(p => <label key={p.panel_id} className="check"><input type="checkbox" checked={used.includes(p.panel_id)} disabled={busy} onChange={e => void change(p.panel_id, e.target.checked)} /> <span>{p.name} v{p.version}</span></label>)}
    {!!panels?.length && <small>{t("casePanels.help")}</small>}
    {error && <p className="form-message" role="alert">{say(error)}</p>}
  </fieldset>;
}
