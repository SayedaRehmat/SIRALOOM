"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

/** Before the start: without recorded findings the genes cannot be ordered by what the patient has. */
export function FindingsNotice({ caseId }: { caseId: string }) {
  const { t } = useLanguage();
  const [waiting, setWaiting] = useState<number | null>(null);
  useEffect(() => {
    let stopped = false;
    Promise.all([apiJson(`/cases/${caseId}/phenotypes`), apiJson(`/cases/${caseId}`), apiJson(`/cases/${caseId}/pedigree`)]).then(([a, b, c]) => {
      // A finding of a relative does not describe the patient.
      const patient = (c?.members ?? []).filter((m: { is_proband?: boolean }) => m.is_proband).map((m: { id: string }) => m.id);
      const recorded = (a?.phenotypes ?? []).filter((r: { subject_member_id?: string | null }) => !r.subject_member_id || patient.includes(r.subject_member_id)), order = b?.clinical_context?.order_phenotypes ?? [];
      if (!stopped) setWaiting(recorded.length ? null : order.length);
    }).catch(() => undefined);
    return () => { stopped = true; };
  }, [caseId]);
  if (waiting === null) return null;
  return <div className="ready-callout warning-callout" role="note"><strong>{t("findings.none")}</strong>
    <p>{waiting > 0 ? `${t("findings.waiting")}: ${waiting}. ` : ""}{t("findings.why")}</p>
    <Link className="button small" href="/app/case/clinical">{t("findings.open")}</Link></div>;
}
