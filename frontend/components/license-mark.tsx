"use client";
import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { errorText } from "../lib/server-text";

type Mark = { kind: "LICENSED" | "TEST_COPY" | "NO_LICENSE"; licensee?: string; license_id?: string; edition?: string } | null;

/** The laboratory that this copy of SIRALOOM belongs to. The same line stands at the foot of every report page. */
export function LicenseMark({ active }: { active: boolean }) {
  const { t } = useLanguage();
  const [mark, setMark] = useState<Mark>(null);
  useEffect(() => { if (active) apiJson("/platform/license").then(s => setMark(s.mark ?? null)).catch(() => undefined); }, [active]);
  if (!mark) return null;
  if (mark.kind !== "LICENSED") return <small className="license-mark" role="note">{t(mark.kind === "TEST_COPY" ? "license.testCopy" : "license.none")}</small>;
  if (mark.edition === "evaluation") return <small className="license-mark" role="note">{t("license.trial")} <bdi>{mark.licensee}</bdi></small>;
  return <small className="license-mark">{t("license.licensedTo")} <bdi>{mark.licensee}</bdi></small>;
}

const WARN_DAYS = 14;

/** Says on every page that the license ended, or ends soon: before, a laboratory learned it from an analysis that did not start. */
export function LicenseNotice({ active }: { active: boolean }) {
  const { t } = useLanguage();
  const [until, setUntil] = useState<string | null>(null);
  const [notices, setNotices] = useState<string[]>([]);
  useEffect(() => {
    if (active) apiJson("/platform/license").then(s => { setNotices(s.notices ?? []); setUntil(s.enforcement === "enforce" && ["VALID", "EXPIRED"].includes(s.status) ? s.valid_until ?? null : null); }).catch(() => undefined);
  }, [active]);
  const problems = notices.map(x => <p className="notice todo" role="status" key={x}>{errorText(x)}</p>);
  if (!until) return problems.length ? <>{problems}</> : null;
  const left = (new Date(until).getTime() - Date.now()) / 86_400_000;
  if (left > WARN_DAYS) return problems.length ? <>{problems}</> : null;
  return <>{problems}<p className="notice todo" role="status">{t(left > 0 ? "license.endsSoon" : "license.ended").replace("{date}", until.slice(0, 10))}</p></>;
}

type Usage = { users?: { used: number; limit: number }; analyses?: { used: number; limit: number; until: string } };

/** How much of a license with limits is used. A license without limits shows nothing. */
export function LicenseUsage({ version }: { version: unknown }) {
  const { t } = useLanguage();
  const [usage, setUsage] = useState<Usage>({});
  useEffect(() => { apiJson("/platform/license").then(s => setUsage(s.usage ?? {})).catch(() => undefined); }, [version]);
  if (!usage.users && !usage.analyses) return null;
  const fill = (text: string, row: { used: number; limit: number }) => text.replace("{used}", String(row.used)).replace("{limit}", String(row.limit));
  const over = (row: { used: number; limit: number }, full = row.limit + 1) => (row.used >= full ? { color: "var(--sl-danger)", fontWeight: 600 } : undefined);
  return <div className="notice"><strong>{t("license.usage")}</strong>
    {usage.users && <p style={over(usage.users)}>{fill(t("license.users"), usage.users)}</p>}
    {usage.analyses && <p style={over(usage.analyses, usage.analyses.limit)}>{fill(t("license.analyses"), usage.analyses).replace("{date}", usage.analyses.until)}</p>}
    {usage.users && usage.users.used > usage.users.limit && <p style={over(usage.users)}>{t("license.tooMany")}</p>}
  </div>;
}
