"use client";

import { useEffect, useMemo, useState } from "react";
import { useLanguage } from "../lib/i18n";

type Row = Record<string, string | number | null | unknown>;

const CODING = /missense|stop_gained|stop_lost|start_lost|frameshift|inframe|splice_acceptor|splice_donor|splice_region|protein_altering|coding_sequence|incomplete_terminal/;
const PAGE = 50;

/** Analysed variants of one analysis: filter, page and open a variant for evidence and review. */
export function VariantTable({ rows, selectedId, onSelect, onDownload }: {
  rows: Row[]; selectedId: string; onSelect: (id: string) => void; onDownload: (format: "csv" | "json") => void;
}) {
  const { t, label } = useLanguage();
  const [scope, setScope] = useState<"candidates" | "coding" | "all">("candidates");
  const [gene, setGene] = useState("");
  const [maxAf, setMaxAf] = useState("");
  const [page, setPage] = useState(0);

  const filtered = useMemo(() => {
    const g = gene.trim().toUpperCase();
    const af = maxAf.trim() === "" ? null : Number(maxAf);
    return rows.filter((r) => {
      if (scope === "candidates" && r.interpretation_scope !== "IN_SCOPE") return false;
      if (scope === "coding" && !CODING.test(String(r.consequence ?? ""))) return false;
      if (g && !String(r.gene ?? "").toUpperCase().startsWith(g)) return false;
      if (af !== null && Number.isFinite(af) && typeof r.global_af === "number" && r.global_af > af) return false;
      return true;
    });
  }, [rows, scope, gene, maxAf]);
  useEffect(() => {
    if (filtered.length && !filtered.some((r) => String(r.variant_id) === selectedId)) onSelect(String(filtered[0].variant_id));
  }, [filtered, selectedId, onSelect]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE));
  const current = Math.min(page, pages - 1);
  const visible = filtered.slice(current * PAGE, current * PAGE + PAGE);
  const af = (value: unknown) => (typeof value === "number" ? (value === 0 ? "0" : value < 0.001 ? value.toExponential(1) : value.toFixed(4)) : "—");
  const protein = (value: unknown) => String(value ?? "").split(":").pop() || "—";
  const short = (value: unknown) => { const v = String(value ?? ""); return v.length > 8 ? `${v.slice(0, 6)}…(${v.length})` : v; };
  const consequence = (value: unknown) => String(value ?? "").split(",")[0].replaceAll("_", " ") || "—";

  return (
    <section id="variants" className="panel variants-panel">
      <div className="panel-head">
        <h3>{t("variants.title")}</h3>
        <div className="actions-row">
          <span className="badge neutral">{filtered.length.toLocaleString()} / {rows.length.toLocaleString()}</span>
          <button className="secondary" type="button" onClick={() => onDownload("csv")}>CSV</button>
          <button className="secondary" type="button" onClick={() => onDownload("json")}>JSON</button>
        </div>
      </div>
      <div className="variant-filters">
        <div className="segmented" role="group" aria-label={t("variants.scope")}>
          <button type="button" className={scope === "candidates" ? "active" : ""} onClick={() => { setScope("candidates"); setPage(0); }}>{t("variants.scopeCandidates")} ({rows.filter((r) => r.interpretation_scope === "IN_SCOPE").length})</button>
          <button type="button" className={scope === "coding" ? "active" : ""} onClick={() => { setScope("coding"); setPage(0); }}>{t("variants.scopeCoding")}</button>
          <button type="button" className={scope === "all" ? "active" : ""} onClick={() => { setScope("all"); setPage(0); }}>{t("variants.scopeAll")}</button>
        </div>
        <input aria-label={t("variants.gene")} placeholder={t("variants.gene")} value={gene} onChange={(e) => { setGene(e.target.value); setPage(0); }} />
        <input aria-label={t("variants.maxAf")} placeholder={t("variants.maxAf")} inputMode="decimal" value={maxAf} onChange={(e) => { setMaxAf(e.target.value); setPage(0); }} />
      </div>
      {rows.length === 0 ? <div className="empty"><strong>{t("workspace.waitingAnalysis")}</strong></div> : (
        <div className="table-wrap">
          <table className="sl-table variant-table">
            <thead><tr>
              <th>{t("variants.gene")}</th><th>{t("variants.variant")}</th><th>{t("variants.consequence")}</th><th>{t("variants.protein")}</th>
              <th>{t("variants.gnomad")}</th><th>{t("variants.clinvar")}</th><th>{t("variants.classification")}</th><th>{t("variants.review")}</th>
            </tr></thead>
            <tbody>
              {visible.length === 0 && <tr><td colSpan={8} className="muted">{t("variants.noneMatch")}</td></tr>}
              {visible.map((r) => {
                const id = String(r.variant_id);
                return (
                  <tr key={id} className={selectedId === id ? "selected" : ""} onClick={() => onSelect(id)} tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter") onSelect(id); }}>
                    <td><strong>{String(r.gene || "—")}</strong></td>
                    <td><code title={`${r.reference}>${r.alternate}`}>{String(r.chromosome)}:{Number(r.position).toLocaleString("en-US")} {short(r.reference)}&gt;{short(r.alternate)}</code></td>
                    <td>{consequence(r.consequence)}</td>
                    <td><code>{protein(r.protein_change)}</code></td>
                    <td>{af(r.global_af)}{r.population_qc === "SOURCE_QC_FAILED" && <span className="badge danger qc-flag" title={t("variants.gnomadQcFailedHelp")}>{t("variants.gnomadQcFailed")}</span>}</td>
                    <td>{r.clinvar_significance ? label(String(r.clinvar_significance)) : "—"}</td>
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
