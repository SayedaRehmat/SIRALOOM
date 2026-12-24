"use client";
import { useLanguage } from "../lib/i18n";

export type Support = { depth: number | null; variant_reads: number | null; fraction: number | null; genotype_quality: number | null; notes: string[] };

/** The patient's own reads at this variant: how many, how many carry it, and the genotype quality. */
export function ReadSupport({ support, withNotes = false }: { support?: Support | null; withNotes?: boolean }) {
  const { t, say } = useLanguage();
  if (!support) return null;
  const parts = [
    support.variant_reads != null && support.depth != null ? `${support.variant_reads}/${support.depth} ${t("review.readsOf")}` : support.depth != null ? `DP ${support.depth}` : "",
    support.fraction != null ? `${Math.round(support.fraction * 100)}%` : "",
    support.genotype_quality != null ? `GQ ${support.genotype_quality}` : "",
  ].filter(Boolean);
  return <small>{parts.join(" · ")}{withNotes && support.notes.map(n => <span key={n} style={{ display: "block" }}>{say(n)}</span>)}</small>;
}
