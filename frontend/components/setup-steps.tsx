"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { LAB_OPERATIONS_ROLES, myRole } from "../lib/my-role";

type Step = { id: string; done: boolean; href: string; missing: string[] };

/** What a new laboratory still has to do before its first patient; gone when everything is done. */
export function SetupSteps() {
  const { t, say } = useLanguage();
  const [steps, setSteps] = useState<Step[]>([]);
  useEffect(() => { myRole().then(role => LAB_OPERATIONS_ROLES.includes(role) ? apiJson("/system/setup-steps") : null).then((d: any) => setSteps(d?.steps ?? [])).catch(() => undefined); }, []);
  if (!steps.length || steps.every(s => s.done)) return null;
  const next = steps.find(s => !s.done);
  return <section className="panel setup-steps">
    <div className="panel-head"><h3>{t("setup.stepsTitle")}</h3><span className="badge neutral">{steps.filter(s => s.done).length} / {steps.length}</span></div>
    <ol>{steps.map(s => <li key={s.id} data-done={s.done} data-next={s === next}>
      <span className="setup-mark" aria-label={s.done ? t("setup.done") : t("setup.toDo")}>{s.done ? "✓" : ""}</span>
      <div><strong>{t(`setup.step.${s.id}` as never)}</strong><small>{s.missing.length ? `${t("setup.stillMissing")} ${s.missing.map(m => say(m)).join(", ")}` : t(`setup.stepHelp.${s.id}` as never)}</small></div>
      {!s.done && <Link className={s === next ? "primary link-button" : "secondary link-button"} href={s.href}>{t("dashboard.open")}</Link>}
    </li>)}</ol>
  </section>;
}
