"use client";
import { useState } from "react";
import { useLanguage } from "../lib/i18n";

type Value = { address: string };

/** Where "Open reads" goes: IGV on the user's computer, or the laboratory's own viewer. */
export function ReadViewerPolicy({ policy, canEdit, saving, save }: {
  policy?: { version: number; sop_reference: string; value: Value }; canEdit: boolean; saving: boolean;
  save: (key: string, value: Value, sop: string, reason: string) => Promise<boolean>;
}) {
  const { t } = useLanguage();
  const [draft, setDraft] = useState<string | null>(null);
  const [sop, setSop] = useState("");
  const [reason, setReason] = useState("");
  const address = draft ?? policy?.value.address ?? "";
  return <>
    <h3 className="settings-subhead" id="read-viewer">{t("policies.readViewer")}</h3>
    <p className="muted">{policy ? `v${policy.version} · ${policy.sop_reference}` : t("policies.readViewerDefault")}</p>
    <p className="muted">{t("policies.readViewerHelp")} <code dir="ltr">{"{locus} {chromosome} {position} {start} {end} {genome} {build} {sample} {case}"}</code></p>
    <div className="m10-form-grid">
      <label style={{ gridColumn: "1 / -1" }}>{t("policies.readViewerAddress")}<input dir="ltr" value={address} disabled={!canEdit} onChange={e => setDraft(e.target.value)} maxLength={1000}
        placeholder="http://localhost:60151/load?file=https://files.lab.example/{sample}.bam&locus={locus}&genome={genome}&merge=false" /></label>
      {canEdit && <>
        <label>{t("policies.sop")}<input value={sop} onChange={e => setSop(e.target.value)} maxLength={200} placeholder="SOP-IT-002" /></label>
        <label>{t("policies.reason")}<input value={reason} onChange={e => setReason(e.target.value)} maxLength={2000} /></label>
        <button type="button" className="primary" disabled={saving || !sop.trim() || reason.trim().length < 10}
          onClick={() => void save("READ_VIEWER", { address: address.trim() }, sop, reason).then(ok => { if (ok) { setReason(""); setDraft(null); } })}>{t("policies.approveReadViewer")}</button>
      </>}
    </div>
  </>;
}
