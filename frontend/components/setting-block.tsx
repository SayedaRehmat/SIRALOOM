"use client";

import { type ReactNode } from "react";
import { useLanguage } from "../lib/i18n";

/** One laboratory setting, folded: its name and whether the laboratory has set it. Opened by a click or by a link to its id. */
export function SettingBlock({ id, title, version, hidden, children }: { id: string; title: string; version?: number; hidden?: boolean; children: ReactNode }) {
  const { t } = useLanguage();
  return <details className="setting-block" id={id} hidden={hidden}>
    <summary><strong>{title}</strong><span className={`badge ${version ? "success" : "neutral"}`}>{version ? `${t("settings.set")} · v${version}` : t("settings.default")}</span></summary>
    <div className="setting-body">{children}</div>
  </details>;
}
