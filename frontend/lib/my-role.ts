"use client";

import { useEffect, useState } from "react";
import { apiJson } from "./api-client";

// The same lists as the API (storage.py, system.py, resources.py). A page does not ask for what the role may not read.
export const LAB_OPERATIONS_ROLES = ["platform_admin", "organization_admin", "lab_director", "bioinformatician", "lab_scientist"];
export const CASE_WRITE_ROLES = ["platform_admin", "organization_admin", "lab_director", "clinical_geneticist", "bioinformatician", "lab_scientist"];
export const REVIEW_ROLES = ["platform_admin", "organization_admin", "lab_director", "clinical_geneticist", "reviewer"];
export const PANEL_ADMIN_ROLES = ["organization_admin", "lab_director", "clinical_geneticist", "bioinformatician"];
export const ERASE_ROLES = ["platform_admin", "organization_admin", "lab_director"];
export const RESOURCE_WORK_ROLES = ["platform_admin", "organization_admin", "lab_director", "bioinformatician"];

export const myRole = (): Promise<string> => apiJson("/auth/session").then((s: any) => String(s?.role ?? "")).catch(() => "");

/** null until the role is known. */
export function useMyRole(enabled = true): string | null {
  const [role, setRole] = useState<string | null>(null);
  useEffect(() => {
    if (!enabled) { setRole(null); return; }
    let current = true;
    void myRole().then(r => { if (current) setRole(r); });
    return () => { current = false; };
  }, [enabled]);
  return role;
}
