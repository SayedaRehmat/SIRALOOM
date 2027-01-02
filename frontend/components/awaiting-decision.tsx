"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";
import { useAnalysisFinished } from "../lib/analysis-state";
import { uiLocale } from "../lib/locale";
import type { TranslationKey } from "../lib/messages";

type Variant = { variant_id: string; gene: string | null; consequence?: string | null; coding_change?: string | null; protein_change?: string | null;
  chromosome: string; position: number; reference: string; alternate: string };
type Item = Variant & { suggested_class: string | null; can_set_aside: boolean; known_in_clinvar?: boolean; no_result_in_patient?: boolean; second_fault?: string[]; closes_alone?: boolean; set_aside_before?: { reason_code: string; reason: string | null; evidence_unchanged: boolean } | null; earlier?: Array<{ classification: string; case_identifier: string; approved_at: string | null }>; criteria: Array<{ criterion: string; strength: string }> };
type Aside = Variant & { reason_code: string; reason: string | null; decided_at: string };
type Data = { total: number; items: Item[]; open_total: number; can_set_aside_total: number; choose_yourself_total?: number; no_known_disease?: string[]; as_before_total?: number; set_aside: Aside[]; set_aside_total?: number };

const REASONS = ["PHENOTYPE_DOES_NOT_FIT", "INHERITANCE_DOES_NOT_FIT", "NOT_ENOUGH_EVIDENCE", "LIKELY_NOT_DISEASE_CAUSING", "TECHNICAL_ARTEFACT", "OTHER"];
const afterColon = (v?: string | null) => (v ?? "").split(":").pop() ?? "";
const short = (s: string) => (s.length > 12 ? `${s.slice(0, 10)}…(${s.length})` : s);

export function VariantName({ v }: { v: Variant }) {
  const { label } = useLanguage();
  return (
    <div className="queue-main">
      <strong>{v.gene ?? "—"}{v.coding_change || v.protein_change ? ` · ${afterColon(v.coding_change)} ${v.protein_change ? `(${afterColon(v.protein_change)})` : ""}` : ""}</strong>
      <small dir="ltr">{v.chromosome}:{v.position} {short(v.reference)} → {short(v.alternate)}</small>
      {v.consequence && <small>{v.consequence.split(",").map(c => label(c.trim())).join(", ")}</small>}
    </div>
  );
}

/** Candidates without a class yet, strongest first, and the ones a reviewer has set aside as "not reported". */
export function AwaitingDecision({ analysisId, selected, canDecide, noneYet, changed, onChanged }: { analysisId: string; noneYet?: boolean; changed?: string; selected?: string; canDecide?: boolean; onChanged?: () => void }) {
  const { t, label } = useLanguage();
  const finished = useAnalysisFinished();
  const [data, setData] = useState<Data | null>(null);
  const [chosen, setChosen] = useState<string[]>([]);
  const [reasonCode, setReasonCode] = useState("PHENOTYPE_DOES_NOT_FIT");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; ok: boolean } | null>(null);

  const turn = useRef(0);
  const load = useCallback(async () => {
    const mine = ++turn.current;
    if (!analysisId) return;
    const found = await apiJson(`/analyses/${analysisId}/review-queue/awaiting`);
    if (mine === turn.current) setData(found);   // a late answer may belong to another analysis
  }, [analysisId]);
  useEffect(() => { setData(null); setChosen([]); setMessage(null); load().catch(e => setMessage({ text: e instanceof Error ? e.message : String(e), ok: false })); }, [load]);

  // A class approved beside this list takes the variant out of it.
  const seen = useRef(changed);
  useEffect(() => { if (seen.current !== changed) { seen.current = changed; load().catch(() => undefined); } }, [changed, load]);

  const act = async (run: () => Promise<unknown>, done: TranslationKey) => {
    setBusy(true); setMessage(null);
    try { await run(); setChosen([]); setReason(""); await load(); setMessage({ text: t(done), ok: true }); onChanged?.(); }
    catch (e) { setMessage({ text: e instanceof Error ? e.message : String(e), ok: false }); }
    finally { setBusy(false); }
  };
  const setAside = (ids: string[] | null) => act(() => apiJson(`/analyses/${analysisId}/review-queue/set-aside`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ variant_ids: ids, reason_code: reasonCode, reason: reason.trim() || null }) }), "review.asideDone");
  const asBefore = () => act(() => apiJson(`/analyses/${analysisId}/review-queue/set-aside`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ as_before: true }) }), "review.asideDone");
  const bringBack = (id: string) => act(() => apiJson(`/analyses/${analysisId}/review-queue/set-aside/${id}`, { method: "DELETE" }), "review.asideUndone");

  const alone = new Set((data?.items ?? []).filter(i => i.closes_alone).map(i => i.variant_id));   // listed as pathogenic in ClinVar: one at a time
  const known = chosen.length === 1 && alone.has(chosen[0]);

  if (!data && message) return <p role="alert" className="danger-text">{message.text} <button className="secondary" type="button" onClick={() => { setMessage(null); load().catch(e => setMessage({ text: e instanceof Error ? e.message : String(e), ok: false })); }}>{t("workspace.pageErrorRetry")}</button></p>;
  if (!data) return <p className="quiet" role="status">{t("variants.loading")}</p>;   // nothing here would look like nothing to decide
  if ((!data.items.length && !data.set_aside.length && !data.open_total)) return noneYet ? <p>{t(finished === false ? "caseTabs.listNotReady" : finished ? "review.nothingToClassify" : "variants.loading")}</p> : null;
  return (
    <section className="awaiting-decision">
      {noneYet && data.items.length > 0 && <p className="muted">{t("review.refreshHelp")}</p>}
      {data.items.length > 0 && <>
        <h3>{t("review.awaiting")} · {data.total}</h3>
        <p className="quiet">{t("review.awaitingHelp")}</p>
        <div className="queue-list">{data.items.map(i => (
          <div className={`queue-item awaiting-row ${selected === i.variant_id ? "selected" : ""}`} key={i.variant_id}>
            {canDecide && <input type="checkbox" aria-label={`${t("review.asideChoose")} ${i.gene ?? ""} ${i.chromosome}:${i.position}`} disabled={busy || !(i.can_set_aside || i.closes_alone)}
              title={i.can_set_aside ? undefined : t(i.closes_alone ? "review.asideAlone" : "review.asideRefused")} checked={chosen.includes(i.variant_id)}
              onChange={e => setChosen(c => !e.target.checked ? c.filter(x => x !== i.variant_id) : i.closes_alone ? [i.variant_id] : [...c.filter(x => !alone.has(x)), i.variant_id])}/>}
            <a href={`/app/review?variant=${i.variant_id}`}>
              <VariantName v={i}/>
              <div className="queue-badges">{i.known_in_clinvar && <span className="badge danger">{t("review.knownInClinvar")}</span>}<span className="badge neutral">{i.criteria.length === 0 ? t("review.noCriterionYet") : `${t("review.suggested")}: ${i.suggested_class ? label(i.suggested_class) : t("review.suggestedNone")}`}</span></div>
              {i.no_result_in_patient && <small className="earlier-class">⚠ {t("review.noResultInPatient")}</small>}
              {!!i.second_fault?.length && <small className="earlier-class">⚠ <strong>{t("review.secondFault")}</strong></small>}
              {(i.earlier ?? []).map(e => <small className="earlier-class" key={e.case_identifier + e.approved_at}>{t("review.earlier")}: <strong>{label(e.classification)}</strong> · <bdi style={{ whiteSpace: "nowrap" }}>{e.case_identifier}</bdi>{e.approved_at ? ` · ${new Date(e.approved_at).toLocaleDateString(uiLocale())}` : ""}</small>)}
              {i.set_aside_before && <small className="earlier-class">{t("review.asideBefore")}: {t(`review.aside.${i.set_aside_before.reason_code}` as TranslationKey)}{i.set_aside_before.reason ? ` · ${i.set_aside_before.reason}` : ""}{i.set_aside_before.evidence_unchanged ? "" : <strong> · {t("review.asideEvidenceChanged")}</strong>}</small>}
              <div className="queue-meta">{i.criteria.map(c => <span key={c.criterion}>{c.criterion} {c.strength ? label(c.strength) : ""}</span>)}</div>
            </a>
          </div>))}</div>
        {data.total > data.items.length && <p className="quiet">{t("review.awaitingMore")}</p>}
      </>}
      {canDecide && (data.can_set_aside_total > 0 || alone.size > 0) && <div className="set-aside-box">
        <strong>{t("review.asideTitle")}</strong>
        <p className="quiet">{t("review.asideHelp")}</p>
        {!!data.as_before_total && <div className="actions-row"><button className="secondary" disabled={busy} onClick={asBefore}>{t("review.asideAsBefore")} ({data.as_before_total})</button><small className="quiet">{t("review.asideAsBeforeHelp")}</small></div>}
        <label>{t("review.asideReason")}<select value={reasonCode} onChange={e => setReasonCode(e.target.value)}>
          {REASONS.map(r => <option key={r} value={r}>{t(`review.aside.${r}` as TranslationKey)}</option>)}</select></label>
        <label>{t("review.asideNote")}<input value={reason} onChange={e => setReason(e.target.value)}/></label>
        {known && <p className="danger-text">{t("review.asideAlone")}</p>}
        <div className="actions-row">
          <button className="secondary" disabled={busy || !chosen.length || known && reason.trim().length < 10} onClick={() => setAside(chosen)}>{t("review.asideChosen")} ({chosen.length})</button>
          <button className="ghost" disabled={busy || reason.trim().length < 5 || data.can_set_aside_total === (data.choose_yourself_total ?? 0)} title={t("review.asideAllNeedsReason")} onClick={() => setAside(null)}>{t("review.asideAll")} ({data.can_set_aside_total - (data.choose_yourself_total ?? 0)})</button>
        </div>
        {!!data.choose_yourself_total && <p className="quiet">{t("review.asideChooseYourself").replace("{n}", String(data.choose_yourself_total))}</p>}
        {!!data.no_known_disease?.length && <div className="actions-row"><button className="secondary" disabled={busy} onClick={() => setChosen(c => [...new Set([...c, ...data.no_known_disease!])])}>{t("review.asideNoDisease")} ({data.no_known_disease.length})</button><small className="quiet">{t("review.asideNoDiseaseHelp")}</small></div>}
      </div>}
      {message && <p role="status" className={message.ok ? "ok-text" : "danger-text"}>{message.text}</p>}
      {data.set_aside.length > 0 && <details className="set-aside-list"><summary>{t("review.asideList")} · {data.set_aside_total ?? data.set_aside.length}</summary>
        {(data.set_aside_total ?? 0) > data.set_aside.length && <p className="quiet">{t("review.asideListNewest").replace("{n}", String(data.set_aside.length))}</p>}
        {data.set_aside.map(v => <div className="queue-item" key={v.variant_id}>
          <VariantName v={v}/>
          <div className="queue-meta"><span>{t(`review.aside.${v.reason_code}` as TranslationKey)}{v.reason ? ` · ${v.reason}` : ""}</span></div>
          {canDecide && <button className="ghost" disabled={busy} onClick={() => bringBack(v.variant_id)}>{t("review.asideBack")}</button>}
        </div>)}
      </details>}
    </section>
  );
}
