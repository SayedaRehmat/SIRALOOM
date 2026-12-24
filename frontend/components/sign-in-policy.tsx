"use client";
import { useEffect, useState } from "react";
import { useLanguage } from "../lib/i18n";

type Value = { password_at_signing: boolean; second_factor_required: boolean };
const DEFAULTS: Value = { password_at_signing: true, second_factor_required: false };

export function SignInPolicy({ policy, canEdit, saving, save }: {
  policy?: { version: number; sop_reference: string; value: Value }; canEdit: boolean; saving: boolean;
  save: (key: string, value: Value, sop: string, reason: string) => Promise<boolean>;
}) {
  const { t } = useLanguage();
  const [value, setValue] = useState<Value>(DEFAULTS);
  const [sop, setSop] = useState("");
  const [reason, setReason] = useState("");
  const active = JSON.stringify(policy?.value ?? DEFAULTS);
  useEffect(() => { setValue(JSON.parse(active)); }, [active]);
  return <>
    <h3 className="settings-subhead" id="sign-in-security">{t("policies.signIn")}</h3>
    <p className="muted">{policy ? `v${policy.version} · ${policy.sop_reference}` : t("policies.signInDefault")}</p>
    <div className="m10-form-grid">
      <label className="inline"><input type="checkbox" checked={value.password_at_signing} disabled={!canEdit} onChange={e => setValue({ ...value, password_at_signing: e.target.checked })} />{t("policies.passwordAtSigning")}</label>
      <label className="inline"><input type="checkbox" checked={value.second_factor_required} disabled={!canEdit} onChange={e => setValue({ ...value, second_factor_required: e.target.checked })} />{t("policies.secondRequired")}</label>
      <span />
      {canEdit && <>
        <label>{t("policies.sop")}<input value={sop} onChange={e => setSop(e.target.value)} maxLength={200} placeholder="SOP-IT-001" /></label>
        <label>{t("policies.reason")}<input value={reason} onChange={e => setReason(e.target.value)} maxLength={2000} /></label>
        <button type="button" className="primary" disabled={saving || !sop.trim() || reason.trim().length < 10}
          onClick={() => void save("SIGN_IN_SECURITY", value, sop, reason).then(ok => { if (ok) setReason(""); })}>{t("policies.approveSignIn")}</button>
      </>}
    </div>
  </>;
}
