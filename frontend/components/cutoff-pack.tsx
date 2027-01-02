"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

type Option = { parameters: Record<string, any>; citations: Record<string, { source_type: string; quote: string }>; notes: string[]; check: string | null };
type Proposal = { criterion: string; status: string; options?: Option[]; text?: string[]; note?: string };
type Spec = { id: string; specification_id: string; version: string; gene_scope: string[]; validation_status: string; proposals: Proposal[] };

const key = (specId: string, criterion: string) => `${specId}:${criterion}`;

/** The registry's text without its formatting marks; the stored quote stays as published. */
const plain = (text: string) => text.replace(/<sup>\s*([^<]*?)\s*<\/sup>/g, "^$1").replace(/<[^>]+>/g, "").replace(/(^|[\s(])_([^_\s][^_]*)_(?=[\s,.;:)]|$)/g, "$1$2").replace(/\*\*|__|\\(?=[^A-Za-z0-9\s])/g, "").trim();

/** Expert-panel frequency cut-offs drafted from the published text; the director ticks, chooses and approves. */
export function CutoffPack({ onApplied }: { onApplied?: () => void }) {
  const { t, label, say } = useLanguage();
  const [specs, setSpecs] = useState<Spec[]>([]);
  const [chosen, setChosen] = useState<Record<string, number | undefined>>({});
  const [reason, setReason] = useState("");
  const [reference, setReference] = useState("");
  const [policyReference, setPolicyReference] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try { setSpecs((await apiJson("/clingen/cutoff-proposals")).specifications ?? []); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const rows = useMemo(() => specs.flatMap(spec => spec.proposals
    .filter(p => p.status === "PROPOSED" || p.status === "CHOOSE" || p.status === "CANNOT_CITE" || p.status === "NOT_A_FREQUENCY")
    .map(p => ({ spec, p }))), [specs]);
  const counts = useMemo(() => rows.reduce<Record<string, number>>((acc, r) => ({ ...acc, [r.p.status]: (acc[r.p.status] ?? 0) + 1 }), {}), [rows]);
  const selected = Object.entries(chosen).filter(([, v]) => v !== undefined);

  const selectAllProposed = () => setChosen(prev => {
    const next = { ...prev };
    rows.forEach(({ spec, p }) => { if (p.status === "PROPOSED" && !p.options?.[0]?.check) next[key(spec.id, p.criterion)] = 0; });
    return next;
  });

  const apply = async () => {
    setBusy(true); setMessage("");
    try {
      const items = selected.map(([k, option]) => { const [specification_id, criterion] = k.split(":"); return { specification_id, criterion, option_index: option }; });
      const out = await apiJson("/clingen/cutoff-proposals/accept", { method: "POST", body: JSON.stringify({
        items, reason, validation_reference: reference, policy_reference: policyReference || null, reapprove: true }) });
      const rejected = (out.results ?? []).filter((r: any) => r.status !== "CONFIGURED");
      setMessage(t("cutoffs.applied").replace("{n}", String(out.configured)) + (rejected.length ? ` · ${t("cutoffs.notApplied")}: ${rejected.map((r: any) => `${r.criterion} ${r.detail ?? r.status}`).join("; ")}` : ""));
      setChosen({}); await load(); onApplied?.();
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };

  const fmt = (params: Record<string, any>) => {
    const raw = params.max_allele_frequency ?? params.minimum_allele_frequency;
    // 0.0000029999999999999997 is 0.000003 written by the computer
    const value = Number.isFinite(Number(raw)) && raw !== null && raw !== "" ? Number(Number(raw).toPrecision(8)).toLocaleString("en-US", { maximumFractionDigits: 15, useGrouping: false }) : raw;
    const sign = { LESS_THAN: "<", LESS_THAN_OR_EQUAL: "≤", GREATER_THAN: ">", GREATER_THAN_OR_EQUAL: "≥" }[String(params.comparison)] ?? "";
    return `\u2066${sign} ${value}\u2069 · ${params.population_level ? label(String(params.population_level)) : ""} · \u2066AN ≥ ${params.minimum_allele_number}\u2069${params.strength ? ` · ${label(String(params.strength))}` : ""}`;
  };

  return (
    <section className="panel cutoff-pack">
      <div className="section-heading">
        <div><h2>{t("cutoffs.title")}</h2><p className="muted">{t("cutoffs.intro")}</p></div>
      </div>
      <p className="muted">{t("cutoffs.counts").replace("{proposed}", String(counts.PROPOSED ?? 0)).replace("{choose}", String(counts.CHOOSE ?? 0)).replace("{manual}", String((counts.NOT_A_FREQUENCY ?? 0) + (counts.CANNOT_CITE ?? 0)))}</p>
      <button className="button secondary" type="button" disabled={!rows.some(({ p }) => p.status === "PROPOSED" && !p.options?.[0]?.check)} onClick={selectAllProposed}>{t("cutoffs.selectProposed")}</button>
      <div className="cutoff-list"><table className="sl-table">
        <thead><tr><th /><th>{t("specs.title")}</th><th>{t("specs.gene")}</th><th>{t("cutoffs.criterion")}</th><th>{t("cutoffs.value")}</th><th>{t("cutoffs.source")}</th></tr></thead>
        <tbody>
          {rows.filter(({ p }) => p.status === "PROPOSED" || p.status === "CHOOSE").map(({ spec, p }) => {
            const k = key(spec.id, p.criterion);
            return (
              <tr key={k} className={p.status === "PROPOSED" ? "" : "muted-row"}>
                <td>{p.status === "PROPOSED" && <input type="checkbox" aria-label={`${spec.specification_id} ${p.criterion}`} checked={chosen[k] === 0} disabled={!!p.options?.[0]?.check}
                  onChange={e => setChosen(prev => ({ ...prev, [k]: e.target.checked ? 0 : undefined }))} />}</td>
                <td>{spec.specification_id} v{spec.version}</td>
                <td>{spec.gene_scope.join(", ")}</td>
                <td>{p.criterion}</td>
                <td>
                  {p.status === "PROPOSED" && p.options && <span>{fmt(p.options[0].parameters)}{p.options[0].check ? ` · ${p.options[0].check}` : ""}</span>}
                  {p.status === "CHOOSE" && p.options?.map((o, i) => (
                    <label key={i} className="inline-check"><input type="radio" name={k} checked={chosen[k] === i} disabled={!!o.check}
                      onChange={() => setChosen(prev => ({ ...prev, [k]: i }))} /> {fmt(o.parameters)}</label>
                  ))}
                  {(p.options ?? []).flatMap(o => o.notes).filter((n, i, all) => all.indexOf(n) === i).map(n => <small key={n} className="cutoff-note">{say(n)}</small>)}
                </td>
                <td><blockquote className="cutoff-quote">{plain(p.options?.[chosen[k] ?? 0]?.citations ? Object.values(p.options[chosen[k] ?? 0].citations)[0]?.quote ?? "" : (p.text?.[0] ?? ""))}</blockquote></td>
              </tr>
            );
          })}
        </tbody>
      </table></div>
      <div className="cutoff-approve">
        <label>{t("cutoffs.reason")}<input value={reason} onChange={e => setReason(e.target.value)} minLength={10} required /></label>
        <label>{t("cutoffs.reference")}<input value={reference} onChange={e => setReference(e.target.value)} required /></label>
        <label>{t("cutoffs.policyReference")}<input value={policyReference} onChange={e => setPolicyReference(e.target.value)} /></label>
        <button className="button" type="button" disabled={busy || !selected.length || reason.trim().length < 10 || !reference.trim()} onClick={() => void apply()}>
          {t("cutoffs.apply").replace("{n}", String(selected.length))}
        </button>
      </div>
      {message && <p className="form-message" role="status">{message}</p>}
      {rows.some(({ p }) => p.status === "NOT_A_FREQUENCY" || p.status === "CANNOT_CITE") && <details><summary>{t("cutoffs.manualList")}</summary>
        <div className="cutoff-list"><table className="sl-table"><tbody>{rows.filter(({ p }) => p.status === "NOT_A_FREQUENCY" || p.status === "CANNOT_CITE").map(({ spec, p }) => (
          <tr key={key(spec.id, p.criterion)}><td>{spec.specification_id} v{spec.version}</td><td>{spec.gene_scope.join(", ")}</td><td>{p.criterion}</td>
            <td>{p.status === "CANNOT_CITE" ? `${t("cutoffs.cannotCite")}: ${p.options?.[0]?.check ?? ""}` : p.note?.includes("confidence interval") ? say(p.note) : t("cutoffs.notFrequency")}</td>
            <td><blockquote className="cutoff-quote">{plain(p.text?.[0] ?? "")}</blockquote></td></tr>))}</tbody></table></div></details>}
    </section>
  );
}
