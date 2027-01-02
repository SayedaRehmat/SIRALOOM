"use client";

import { useEffect, useState } from "react";
import { useLanguage } from "../lib/i18n";
import { scrollToPart } from "../lib/scroll-to";
import { uiLocale } from "../lib/locale";

type Row = Record<string, string | number | null | unknown>;

const PAGE = 50;

/** Analysed variants of one analysis, filtered and paged on the server (an exome holds ~60k
 *  variants and a genome ~5 million; the browser never loads the complete report). */
export type VariantPage = { total: number; variants: Row[]; queryKey?: string };
export function VariantTable({ fetchPage, refreshKey, selectedId, onSelect, onDownload }: {
  fetchPage: (params: { view: string; gene: string; maxAf: string; offset: number; limit: number }) => Promise<VariantPage>;
  refreshKey: string; selectedId: string; onSelect: (id: string, row?: Record<string, unknown>) => void; onDownload: (format: "csv" | "json") => void;
}) {
  const { t, label, say } = useLanguage();
  const [scope, setScope] = useState<"candidates" | "coding" | "all">("candidates");
  const [gene, setGene] = useState("");
  const [maxAf, setMaxAf] = useState("");
  const [page, setPage] = useState(0);
  const [result, setResult] = useState<VariantPage | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // A different analysis (or a refresh after review) starts again at the first page.
  useEffect(() => { setPage(0); }, [refreshKey]);
  useEffect(() => {
    if (!refreshKey) { setResult(null); return; }
    let cancelled = false;
    // Rows of the previous query must not stay selectable under the new filters.
    setResult(null); setLoading(true); setError("");
    const timer = window.setTimeout(() => {
      const fetchedFor = `${refreshKey}|${scope}|${gene}|${maxAf}`;
      fetchPage({ view: scope, gene: gene.trim(), maxAf: maxAf.trim(), offset: page * PAGE, limit: PAGE })
        .then((data) => { if (!cancelled) setResult({ ...data, queryKey: fetchedFor }); })
        .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : String(e)); })
        .finally(() => { if (!cancelled) setLoading(false); });
    }, gene || maxAf ? 350 : 0);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [fetchPage, refreshKey, scope, gene, maxAf, page]);

  const badAf = maxAf.trim() !== "" && !(Number(maxAf) >= 0 && Number(maxAf) <= 1);   // "0,01" was left out without a word
  const rows = result?.variants ?? [];
  const total = result?.total ?? 0;
  // Every filter (view, gene, maximum AF) is applied on the server before paging.
  const visible = rows;
  // Auto-select only when the analysis or the filters change, not when the user pages.
  const queryKey = `${refreshKey}|${scope}|${gene}|${maxAf}`;
  const [autoSelectedFor, setAutoSelectedFor] = useState("");
  useEffect(() => {
    // Only rows fetched for the current query count; rows of the previous query are ignored.
    if (!result || result.queryKey !== queryKey || autoSelectedFor === queryKey) return;
    setAutoSelectedFor(queryKey);
    if (!visible.length) { onSelect(""); return; }   // nothing found: the variant opened before must not stay below
    const same = visible.find((r) => String(r.variant_id) === selectedId);
    if (same) onSelect(selectedId, same);
    else onSelect(String(visible[0].variant_id), visible[0]);
  }, [visible, selectedId, onSelect, queryKey, autoSelectedFor, result?.queryKey]);
  const pages = Math.max(1, Math.ceil(total / PAGE));
  const current = Math.min(page, pages - 1);
  const af = (value: unknown) => (typeof value === "number" ? (value === 0 ? "0" : value < 0.001 ? value.toExponential(1) : value.toFixed(4)) : "—");
  const protein = (value: unknown) => String(value ?? "").split(":").pop() || "—";
  const short = (value: unknown) => { const v = String(value ?? ""); return v.length > 8 ? `${v.slice(0, 6)}…(${v.length})` : v; };

  // The details stand below a list of fifty rows: without this a click looked as if nothing had happened.
  const show = (id: string) => { onSelect(id, visible.find((r) => String(r.variant_id) === id)); scrollToPart(document.getElementById("evidence")); };

  return (
    <section id="variants" className="panel variants-panel">
      <div className="panel-head">
        <h3>{t("variants.title")}</h3>
        <div className="actions-row">
          <span className="badge neutral">{loading ? "…" : total.toLocaleString(uiLocale())}</span>
          <button className="secondary" type="button" onClick={() => onDownload("csv")}>CSV</button>
          <button className="secondary" type="button" onClick={() => onDownload("json")}>JSON</button>
        </div>
      </div>
      <div className="variant-filters">
        <div className="segmented" role="group" aria-label={t("variants.scope")}>
          <button type="button" className={scope === "candidates" ? "active" : ""} onClick={() => { setScope("candidates"); setPage(0); }}>{t("variants.scopeCandidates")}</button>
          <button type="button" className={scope === "coding" ? "active" : ""} onClick={() => { setScope("coding"); setPage(0); }}>{t("variants.scopeCoding")}</button>
          <button type="button" className={scope === "all" ? "active" : ""} onClick={() => { setScope("all"); setPage(0); }}>{t("variants.scopeAll")}</button>
        </div>
        <input aria-label={t("variants.gene")} placeholder={t("variants.gene")} value={gene} onChange={(e) => { setGene(e.target.value); setPage(0); }} />
        <input aria-label={t("variants.maxAf")} placeholder={t("variants.maxAf")} inputMode="decimal" value={maxAf} onChange={(e) => { setMaxAf(e.target.value); setPage(0); }} />
      </div>
      {badAf && <div className="notice error-notice" role="alert">{t("triage.frequencyRange")}</div>}
      {error && <div className="notice error-notice">{error}</div>}
      {!refreshKey ? <div className="empty"><strong>{t("workspace.waitingAnalysis")}</strong></div> : loading && !result ? <div className="empty"><strong>{t("variants.loading")}</strong></div> : (
        <div className="table-wrap">
          <table className="sl-table variant-table">
            <thead><tr>
              <th>{t("variants.gene")}</th><th>{t("variants.variant")}</th><th>{t("variants.consequence")}</th><th>{t("variants.protein")}</th>
              <th>{t("variants.gnomad")}</th><th>{t("variants.clinvar")}</th><th>{t("variants.classification")}</th><th>{t("variants.review")}</th>
            </tr></thead>
            <tbody>
              {visible.length === 0 && <tr><td colSpan={8} className="muted">{t(scope === "candidates" && !gene && !maxAf ? "variants.noCandidates" : "variants.noneMatch")}</td></tr>}
              {visible.map((r) => {
                const id = String(r.variant_id);
                return (
                  <tr key={id} className={selectedId === id ? "selected" : ""} onClick={() => show(id)} tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter") show(id); }}>
                    <td><strong>{String(r.gene || "—")}</strong></td>
                    <td><code title={`${r.reference}>${r.alternate}`}>{String(r.chromosome)}:{Number(r.position).toLocaleString("en-US")} {short(r.reference)}&gt;{short(r.alternate)}</code></td>
                    <td>{r.consequence ? label(String(r.consequence).split(",")[0]) : "—"}</td>
                    <td><code>{protein(r.protein_change)}</code></td>
                    <td>{af(r.global_af)}{" "}{r.population_qc === "SOURCE_QC_FAILED" && <span className="badge danger qc-flag" title={t("variants.gnomadQcFailedHelp")}>{t("variants.gnomadQcFailed")}</span>}</td>
                    <td title={String(r.clinvar_review_status || "")}>{r.clinvar_significance ? say(label(String(r.clinvar_significance))) : "—"}</td>
                    <td>{label(String(r.classification ?? "NOT_ASSESSED"))}</td>
                    <td><span className={`badge ${r.review_status === "APPROVED" || r.review_status === "SIGNED_OFF" ? "success" : "neutral"}`}>{label(String(r.review_status ?? "NOT_REVIEWED"))}</span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {pages > 1 && <div className="pager">
        <button type="button" className="secondary" disabled={current === 0} onClick={() => setPage(current - 1)}>{t("variants.previous")}</button>
        <span>{current + 1} / {pages}</span>
        <button type="button" className="secondary" disabled={current >= pages - 1} onClick={() => setPage(current + 1)}>{t("variants.next")}</button>
      </div>}
    </section>
  );
}
