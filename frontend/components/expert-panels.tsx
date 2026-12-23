"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { uiLocale } from "../lib/locale";

type State = { imported: number; genes: number; waiting: number; approved: number; in_use: number; being_put_in_use: boolean; copy_date: string; copy_count: number; can_manage: boolean };

/** All ClinGen expert-panel rule sets in three steps: add, approve, used by new analyses. */
export function ExpertPanels({ onChanged }: { onChanged?: () => void }) {
  const { t, say } = useLanguage();
  const [state, setState] = useState<State | null>(null);
  const [reason, setReason] = useState("");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => { setState(await apiJson("/clingen/expert-panels")); }, []);
  useEffect(() => { load().catch(e => setMessage(e instanceof Error ? e.message : String(e))); }, [load]);
  useEffect(() => {
    if (!state?.being_put_in_use) return;
    const timer = window.setInterval(() => { load().catch(() => undefined); }, 4000);
    return () => window.clearInterval(timer);
  }, [state?.being_put_in_use, load]);

  const run = async (name: string, action: () => Promise<string>) => {
    setBusy(name); setMessage("");
    try { setMessage(await action()); await load(); onChanged?.(); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(""); }
  };
  const add = (source: "INTERNET" | "COPY") => run(source, async () => {
    const r = await apiJson("/clingen/expert-panels/import", { method: "POST", body: JSON.stringify({ source }) });
    const missed = (r.not_read ?? []).length ? ` ${t("expertPanels.notRead")}: ${r.not_read.join(", ")}` : "";
    return `${t("expertPanels.added").replace("{n}", String(r.added)).replace("{old}", String(r.already_present))}${r.completed ? ` ${t("expertPanels.completed").replace("{n}", String(r.completed))}` : ""}${missed}`;
  });
  const approve = (event: FormEvent) => { event.preventDefault(); void run("APPROVE", async () => {
    const r = await apiJson("/clingen/expert-panels/approve", { method: "POST", body: JSON.stringify({ reason: reason.trim(), validation_reference: reference.trim() }) });
    setReason(""); setReference("");
    return `${t("expertPanels.approvedNow").replace("{n}", String(r.approved))}${r.cases_flagged_for_reanalysis ? ` ${t("expertPanels.flagged").replace("{n}", String(r.cases_flagged_for_reanalysis))}` : ""}${(r.refused ?? []).map((x: string) => ` ${x}`).join("")}`;
  }); };

  if (!state) return message ? <p className="form-message" role="alert">{say(message)}</p> : null;
  const facts: [string, number][] = [[t("expertPanels.imported"), state.imported], [t("expertPanels.genes"), state.genes], [t("expertPanels.waiting"), state.waiting], [t("expertPanels.inUse"), state.in_use]];
  return (
    <section className="panel expert-panels">
      <h2>{t("expertPanels.title")}</h2>
      <p className="muted">{t("expertPanels.lead")}</p>
      <dl className="fact-row">{facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      {message && <p className="form-message" role="status">{say(message)}</p>}
      {state.being_put_in_use && <p className="form-message" role="status">{t("expertPanels.working")}</p>}
      {!state.being_put_in_use && state.approved > state.in_use && <p className="form-message">{t("expertPanels.notInUse")} <Link href="/app/resources">{t("expertPanels.openReference")}</Link></p>}
      {state.can_manage && <div className="actions-row">
        <button type="button" className={state.imported ? "secondary" : "primary"} disabled={!!busy} onClick={() => void add("INTERNET")}>{busy === "INTERNET" ? t("expertPanels.reading") : t("expertPanels.fromInternet")}</button>
        <button type="button" className="secondary" disabled={!!busy} onClick={() => void add("COPY")}>{busy === "COPY" ? t("expertPanels.reading") : t("expertPanels.fromCopy").replace("{n}", String(state.copy_count)).replace("{date}", new Date(state.copy_date).toLocaleDateString(uiLocale()))}</button>
      </div>}
      {state.can_manage && state.waiting > 0 && <form className="policy-form" onSubmit={approve}>
        <label>{t("expertPanels.reason")}<input value={reason} minLength={10} required onChange={e => setReason(e.target.value)} /></label>
        <label>{t("expertPanels.reference")}<input value={reference} required onChange={e => setReference(e.target.value)} /></label>
        <button type="submit" className="primary" disabled={!!busy}>{busy === "APPROVE" ? t("expertPanels.approving") : t("expertPanels.approve").replace("{n}", String(state.waiting))}</button>
      </form>}
    </section>
  );
}
