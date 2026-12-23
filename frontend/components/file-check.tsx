"use client";

import { useLanguage } from "../lib/i18n";

type Check = {
  record_count?: number; sample_names?: string[]; detected_build?: string | null; fileformat?: string | null;
  errors?: string[]; warnings?: string[]; caller_provenance?: { caller_name?: string; caller_version?: string };
};

/** What the check of an uploaded file found, in words; the full record stays one click away. */
export function FileCheck({ validation }: { validation: unknown }) {
  const { t, say } = useLanguage();
  if (!validation || typeof validation !== "object") return null;
  const v = validation as Check;
  const caller = [v.caller_provenance?.caller_name, v.caller_provenance?.caller_version].filter(Boolean).join(" ");
  const facts: Array<[string, string | undefined]> = [
    [t("fileCheck.caller"), caller || undefined], [t("fileCheck.samples"), v.sample_names?.join(", ")],
    [t("fileCheck.records"), v.record_count?.toLocaleString("en-US")], [t("fileCheck.build"), v.detected_build ?? undefined],
    [t("fileCheck.format"), v.fileformat ?? undefined],
  ];
  return (
    <div className="file-check">
      <dl className="fact-row">{facts.filter(([, value]) => value).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      {(v.errors ?? []).length > 0 && <ul className="file-check-errors">{v.errors!.map(e => <li key={e}>{say(e)}</li>)}</ul>}
      {(v.warnings ?? []).length > 0 && <ul>{v.warnings!.map(w => <li key={w}>{say(w)}</li>)}</ul>}
      <details><summary>{t("fileCheck.technical")}</summary><pre>{JSON.stringify(validation, null, 2)}</pre></details>
    </div>
  );
}
