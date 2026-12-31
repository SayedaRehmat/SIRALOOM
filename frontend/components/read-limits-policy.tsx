"use client";
import { useState } from "react";
import { useLanguage } from "../lib/i18n";

const GNOMAD = { depth: 10, depth_one_copy: 5, genotype_quality: 20, heterozygous_fraction: 0.2 };
type Limits = typeof GNOMAD;

/** Below these limits a call of the patient carries a warning; nothing is removed. */
export function ReadLimitsPolicy({ policy, canEdit, saving, save }: {
  policy?: { version: number; sop_reference: string; value: Limits }; canEdit: boolean; saving: boolean;
  save: (key: string, value: Limits, sop: string, reason: string) => Promise<boolean>;
}) {
  const { t } = useLanguage();
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [sop, setSop] = useState("");
  const [reason, setReason] = useState("");
  const current = policy?.value ?? GNOMAD;
  const shown = (key: keyof Limits) => draft[key] ?? String(current[key]);
  // An empty field is not 0: 0 would switch the warning off.
  const value = Object.fromEntries(Object.keys(GNOMAD).map(k => [k, shown(k as keyof Limits).trim() === "" ? NaN : Number(shown(k as keyof Limits))])) as Limits;
  const valid = [value.depth, value.depth_one_copy, value.genotype_quality].every(n => Number.isInteger(n) && n >= 0)
    && value.heterozygous_fraction >= 0 && value.heterozygous_fraction < 0.5 && sop.trim() !== "" && reason.trim().length >= 10;
  const field = (key: keyof Limits, text: string) => (
    <label>{text}<input inputMode="decimal" value={shown(key)} disabled={!canEdit} onChange={e => setDraft({ ...draft, [key]: e.target.value })} /></label>);
  return <>
    <p className="muted">{policy ? `v${policy.version} · ${policy.sop_reference}` : t("policies.readLimitsDefault")}</p>
    <div className="m10-form-grid">
      {field("depth", t("policies.readDepth"))}
      {field("depth_one_copy", t("policies.readDepthOne"))}
      {field("genotype_quality", t("policies.readQuality"))}
      {field("heterozygous_fraction", t("policies.readFraction"))}
      {canEdit && <>
        <label>{t("policies.sop")}<input value={sop} onChange={e => setSop(e.target.value)} maxLength={200} placeholder="SOP-INT-005" /></label>
        <label>{t("policies.reason")}<input value={reason} onChange={e => setReason(e.target.value)} maxLength={2000} /></label>
        <button type="button" className="primary" disabled={saving || !valid}
          onClick={() => void save("READ_LIMITS", value, sop, reason).then(ok => { if (ok) { setReason(""); setDraft({}); } })}>{t("policies.approveReadLimits")}</button>
      </>}
    </div>
  </>;
}
