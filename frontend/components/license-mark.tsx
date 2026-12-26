"use client";
import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Mark = { kind: "LICENSED" | "TEST_COPY" | "NO_LICENSE"; licensee?: string; license_id?: string } | null;

/** The laboratory that this copy of SIRALOOM belongs to. The same line stands at the foot of every report page. */
export function LicenseMark({ active }: { active: boolean }) {
  const { t } = useLanguage();
  const [mark, setMark] = useState<Mark>(null);
  useEffect(() => { if (active) apiJson("/platform/license").then(s => setMark(s.mark ?? null)).catch(() => undefined); }, [active]);
  if (!mark) return null;
  if (mark.kind !== "LICENSED") return <small className="license-mark" role="note">{t(mark.kind === "TEST_COPY" ? "license.testCopy" : "license.none")}</small>;
  return <small className="license-mark">{t("license.licensedTo")} <bdi>{mark.licensee}</bdi></small>;
}
