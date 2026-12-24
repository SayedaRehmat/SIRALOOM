"use client";
import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

export type SessionSecurity = {
  built_in_account: boolean; password_at_signing: boolean; second_factor: boolean;
  second_factor_setup_required: boolean; recovery_codes_left?: number;
};

export function useSessionSecurity(): [SessionSecurity | null, () => void] {
  const [security, setSecurity] = useState<SessionSecurity | null>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    let live = true;
    apiJson("/auth/session").then(s => { if (live) setSecurity(s.security ?? null); }).catch(() => undefined);
    return () => { live = false; };
  }, [turn]);
  return [security, () => setTurn(n => n + 1)];
}

/** The password again, as the signature of the person who signs. */
export function SigningPassword({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const { t } = useLanguage();
  return <label className="signout-reason">{t("signing.password")}
    <input type="password" autoComplete="current-password" value={value} onChange={e => onChange(e.target.value)} />
    <small>{t("signing.passwordHelp")}</small></label>;
}
