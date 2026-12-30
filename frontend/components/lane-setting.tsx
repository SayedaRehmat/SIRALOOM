"use client";

import { useState } from "react";
import { useLanguage } from "../lib/i18n";

type Policy = { version: number; sop_reference: string; value?: { enabled?: boolean; minimum_level?: number } } | null | undefined;

/** Turning on a kind of interpretation that needs the laboratory's own validation. ``level``: ask for the lowest validated heteroplasmy. */
export function LaneSetting({ policy, canEdit, saving, sopValid, placeholder, level = false, onSave }: {
  policy: Policy; canEdit: boolean; saving: boolean; sopValid: (sop: string, reason: string) => boolean; placeholder: string; level?: boolean;
  onSave: (value: Record<string, unknown>, sop: string, reason: string) => Promise<boolean | undefined>;
}) {
  const { t } = useLanguage();
  const [state, setState] = useState<"on" | "off" | "">("");
  const [validation, setValidation] = useState("");
  const [percent, setPercent] = useState("");
  const [sop, setSop] = useState("");
  const [reason, setReason] = useState("");
  const saved = policy?.value?.minimum_level != null ? String(Number((policy.value.minimum_level * 100).toFixed(2))) : "10";
  const lowest = Number(percent || saved);
  const on = state === "on";
  const valid = Boolean(state) && sopValid(sop, reason) && (!on || (validation.trim().length >= 10 && (!level || (lowest >= 1 && lowest <= 50))));
  const save = async () => {
    const ok = await onSave({ enabled: on, validation: on ? validation : "", ...(level ? { minimum_level: on ? lowest / 100 : Number(saved) / 100 } : {}) }, sop, reason);
    if (ok) { setReason(""); setState(""); }
  };
  return <>
    <p className="muted">{policy ? <>v{policy.version} · {t(policy.value?.enabled ? "policies.cnvOn" : "policies.cnvOff")}{level && policy.value?.enabled && <> · {t("policies.mitoLevel")} <bdi dir="ltr">{saved} %</bdi></>} · {policy.sop_reference}</> : t("policies.cnvOff")}</p>
    {canEdit && <div className="m10-form-grid">
      <label>{t("policies.cnvState")}<select value={state || (policy?.value?.enabled ? "on" : "off")} onChange={(e) => setState(e.target.value as "on" | "off")}>
        <option value="off">{t("policies.cnvOff")}</option><option value="on">{t("policies.cnvOn")}</option></select></label>
      {level && <label>{t("policies.mitoLevel")} (%)<input type="number" dir="ltr" min={1} max={50} step="0.5" value={percent || saved} onChange={(e) => { setPercent(e.target.value); if (policy?.value?.enabled && !state) setState("on"); }} /></label>}
      {on && <label>{t("policies.cnvValidation")}<input value={validation} onChange={(e) => setValidation(e.target.value)} maxLength={2000} /></label>}
      <label>{t("policies.sop")}<input value={sop} onChange={(e) => setSop(e.target.value)} maxLength={200} placeholder={placeholder} /></label>
      <label>{t("policies.reason")}<input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={2000} /></label>
      <button type="button" className="primary" disabled={saving || !valid} onClick={() => void save()}>{t("policies.approveCnv")}</button>
    </div>}
  </>;
}
