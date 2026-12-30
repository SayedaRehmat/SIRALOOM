"use client";

import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Analysis = { analysis_id: string; workflow_id: string; status: string; reference_build: string; created_at: string };

/** Further analyses of the case, of another kind, that the report can include: the newest one of each kind. */
export function JoinedAnalyses({ analysisId, chosen, onChange }: { analysisId: string; chosen: string[]; onChange: (ids: string[]) => void }) {
  const { t, label } = useLanguage();
  const [found, setFound] = useState<Analysis[]>([]);
  useEffect(() => {
    let live = true;
    onChange([]); setFound([]);
    if (!analysisId) return;
    const caseId = window.localStorage.getItem("siraloom.case_id");
    if (!caseId) return;
    apiJson(`/cases/${caseId}`).then(d => {
      if (!live) return;
      const all: Analysis[] = d?.analyses ?? [];
      const own = all.find(a => a.analysis_id === analysisId);
      if (!own) return;
      const newest = new Map<string, Analysis>();
      for (const a of all) if (a.workflow_id !== own.workflow_id && a.reference_build === own.reference_build && !["CANCELLED", "FAILED"].includes(a.status)
        && (!newest.has(a.workflow_id) || newest.get(a.workflow_id)!.created_at < a.created_at)) newest.set(a.workflow_id, a);
      setFound([...newest.values()]);
    }).catch(() => undefined);
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analysisId]);
  if (!found.length) return null;
  return <fieldset className="plain-fieldset"><legend>{t("reports.joined")}</legend>{found.map(a => <label className="inline" key={a.analysis_id}>
    <input type="checkbox" checked={chosen.includes(a.analysis_id)} onChange={e => onChange(e.target.checked ? [...chosen, a.analysis_id] : chosen.filter(x => x !== a.analysis_id))} />
    {t(a.workflow_id === "cnv-v1" ? "cnv.kindCnv" : a.workflow_id === "mito-v1" ? "mito.kind" : a.workflow_id === "gene-copies-v1" ? "genes.title" : a.workflow_id === "repeats-v1" ? "repeats.kind" : a.workflow_id === "pgx-v1" ? "pgx.title" : a.workflow_id === "chromosomes-v1" ? "chromosomes.title" : a.workflow_id === "rearrangements-v1" ? "rearrangements.kind" : "cnv.kindSmall")} · {label(a.status)}</label>)}<small className="muted">{t("reports.joinedHelp")}</small></fieldset>;
}
