"use client";

import { useState } from "react";
import { useLanguage } from "../lib/i18n";
import type { TranslationKey } from "../lib/messages";

type Region = { start: number; end: number; label: string };
export type GeneEntry = { gene: string; basis: string; reference: string; criteria?: string[]; inheritance?: string; minimum_observations?: number; pm1_regions?: Region[] };

const CODES = ["PP2", "BP1", "BS2", "PM1"];
const EMPTY = { gene: "", codes: [] as string[], basis: "", reference: "", inheritance: "AR", minimum: "", regions: "" };

/** "181-245 zinc finger" per line. */
function readRegions(text: string): Region[] | null {
  const rows = text.split("\n").map(r => r.trim()).filter(Boolean).map(r => /^(\d+)\s*[-–]\s*(\d+)\s+(.+)$/.exec(r));
  return rows.length && rows.every(Boolean) ? rows.map(m => ({ start: Number(m![1]), end: Number(m![2]), label: m![3] })) : null;
}

/** Adds one gene to the list that waits for approval; the laboratory does not have to write a file. */
export function GeneCriteriaForm({ onAdd }: { onAdd: (entry: GeneEntry) => void }) {
  const { t } = useLanguage();
  const [v, setV] = useState(EMPTY);
  const has = (code: string) => v.codes.includes(code);
  const regions = has("PM1") ? readRegions(v.regions) : [];
  const ready = v.gene.trim() && v.codes.length > 0 && v.basis.trim() && v.reference.startsWith("https://") && !(has("PP2") && has("BP1"))
    && (!has("BS2") || Number(v.minimum) >= 1) && regions !== null;
  const add = () => {
    onAdd({ gene: v.gene.trim(), criteria: v.codes, basis: v.basis.trim(), reference: v.reference.trim(),
      ...(has("BS2") ? { inheritance: v.inheritance, minimum_observations: Number(v.minimum) } : {}), ...(has("PM1") ? { pm1_regions: regions ?? [] } : {}) });
    setV(EMPTY);
  };
  return (<>
    <label>{t("policies.lofGene")}<input value={v.gene} onChange={e => setV({ ...v, gene: e.target.value.toUpperCase() })} placeholder="MYH7" /></label>
    <label>{t("policies.basis")}<input value={v.basis} onChange={e => setV({ ...v, basis: e.target.value })} /></label>
    <label>{t("policies.lofReference")}<input value={v.reference} onChange={e => setV({ ...v, reference: e.target.value })} placeholder="https://" /></label>
    <fieldset className="gene-criteria-codes"><legend>{t("policies.criteriaForGene")}</legend>
      {CODES.map(code => <label className="inline" key={code}><input type="checkbox" checked={has(code)} onChange={e => setV({ ...v, codes: e.target.checked ? [...v.codes, code] : v.codes.filter(c => c !== code) })} /> <span><strong>{code}</strong> · {t(`policies.code.${code}` as TranslationKey)}</span></label>)}
      {has("PP2") && has("BP1") && <small className="danger-text">{t("policies.pp2bp1")}</small>}
    </fieldset>
    {has("BS2") && <><label>{t("policies.bs2Inheritance")}<select value={v.inheritance} onChange={e => setV({ ...v, inheritance: e.target.value })}><option value="AR">{t("policies.bs2AR")}</option><option value="AD">{t("policies.bs2AD")}</option></select></label>
      <label>{t("policies.bs2Minimum")}<input inputMode="numeric" value={v.minimum} onChange={e => setV({ ...v, minimum: e.target.value.replace(/\D/g, "") })} /></label></>}
    {has("PM1") && <label>{t("policies.pm1Regions")}<textarea rows={3} dir="ltr" value={v.regions} onChange={e => setV({ ...v, regions: e.target.value })} placeholder={"181-245 zinc finger\n300-340 active site"} /></label>}
    <button type="button" className="secondary" disabled={!ready} onClick={add}>{t("policies.lofAdd")}</button>
  </>);
}

/** The approved list and the changes that wait for approval, searchable; a gene can be taken out. */
export function GeneList({ approved, pending, canEdit, onRemove }: { approved: GeneEntry[]; pending: GeneEntry[]; canEdit: boolean; onRemove: (gene: string) => void }) {
  const { t } = useLanguage();
  const [find, setFind] = useState("");
  const rows = pending.length ? pending : approved;
  if (!rows.length) return null;
  const shown = rows.filter(r => !find || r.gene.startsWith(find.toUpperCase())).slice(0, 50);
  return (
    <details className="gene-list" open={pending.length > 0 && pending.length < 20}>
      <summary>{pending.length ? t("policies.listWaiting") : t("policies.listApproved")} · {rows.length}</summary>
      {rows.length > 10 && <input aria-label={t("policies.findGene")} placeholder={t("policies.findGene")} value={find} onChange={e => setFind(e.target.value)} />}
      <table className="sl-table"><tbody>{shown.map(r => <tr key={r.gene}>
        <td><strong>{r.gene}</strong></td><td>{(r.criteria ?? []).join(", ")}{r.criteria?.includes("BS2") ? ` · \u2066${r.inheritance} ≥ ${r.minimum_observations}\u2069` : ""}{(r.pm1_regions ?? []).map(g => ` · ${g.start}–${g.end} ${g.label}`).join("")}</td>
        <td><small>{r.basis}</small></td><td><a href={r.reference} target="_blank" rel="noreferrer">{t("policies.lofReference")}</a></td>
        {canEdit && <td>{rows.length > 1 && <button type="button" className="text-button" onClick={() => onRemove(r.gene)}>{t("policies.remove")}</button>}</td>}
      </tr>)}</tbody></table>
      {rows.length > shown.length && <small className="muted">{t("policies.findMore")}</small>}
    </details>
  );
}
