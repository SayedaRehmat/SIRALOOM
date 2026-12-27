"use client";
import { type ReactNode } from "react";
import { useLanguage } from "../lib/i18n";
import { CASE_WRITE_ROLES, useMyRole } from "../lib/my-role";

/** What the server refuses for this role is shown switched off, with the reason, instead of a button that only gives an error. */
export function RoleFence({ roles = CASE_WRITE_ROLES, quiet = false, children }: { roles?: string[]; quiet?: boolean; children: ReactNode }) {
  const { t } = useLanguage();
  const role = useMyRole();
  const off = !!role && !roles.includes(role);
  return <fieldset className="role-fence" disabled={off}>{off && !quiet && <p className="notice" role="note">{t("role.readOnly")}</p>}{children}</fieldset>;
}
