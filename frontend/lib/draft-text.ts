import type { TranslationKey } from "./messages";

export type DraftFacts = {
  gene?: string | null; coding_change?: string | null; protein_change?: string | null; copies?: number | null; effect?: string | null;
  unclear?: boolean; frequency?: number | null; frequency_of_all?: boolean; population_status?: string | null; absent_where_read?: boolean; clinvar?: { class: string; review_status: string } | null;
  origin?: string | null; parents_confirmed?: boolean; scores?: Record<string, number>; diseases?: { name: string; class: string }[];
  findings?: { disease: string; fits: string[]; total: number } | null; criteria?: { criterion: string; strength: string }[]; class?: string | null;
};

/** A first draft of the text on the report from stored facts, one sentence each. The conclusion is left to the geneticist. */
export function draftText(f: DraftFacts, t: (key: TranslationKey) => string, label: (code: string) => string, say: (text: string) => string): string {
  const put = (key: string, values: Record<string, string | number> = {}) =>
    Object.entries(values).reduce((text, [name, value]) => text.replaceAll(`{${name}}`, String(value)), t(`draft.${key}` as TranslationKey));
  const name = [f.gene, f.coding_change, f.protein_change ? `(${f.protein_change})` : ""].filter(Boolean).join(" ");
  const out: string[] = [];
  out.push(put(f.unclear ? "unclear" : f.copies === 2 ? "twoCopies" : f.copies === 1 ? "oneCopy" : "variant", { v: name }));
  if (f.effect) out.push(put("effect", { e: label(f.effect) }));
  if (f.frequency) out.push(put(f.frequency_of_all ? "frequencyAll" : "frequency", { f: f.frequency < 0.001 ? f.frequency.toExponential(1) : String(Number(f.frequency.toPrecision(2))) }));
  else if (f.absent_where_read) out.push(put("absent"));
  else if (f.population_status) out.push(put(({ NOT_FOUND: "notListed", SOURCE_QC_FAILED: "gnomadWarns" } as Record<string, string>)[f.population_status] ?? "notRead"));
  if (f.clinvar) out.push(put("clinvar", { c: f.clinvar.class.split("/").map(label).join(" / "), s: say(f.clinvar.review_status) }));
  const origin: Record<string, string> = { MATERNAL: "mother", PATERNAL: "father", AMBIGUOUS: "both", DE_NOVO_CANDIDATE: f.parents_confirmed ? "newConfirmed" : "newOpen",
    NOT_SEEN_PARENT_UNCLEAR: "newUnclear", MATERNAL_ONE_PARENT_TESTED: "motherOnly", PATERNAL_ONE_PARENT_TESTED: "fatherOnly" };
  if (f.origin && origin[f.origin]) out.push(put(origin[f.origin]));
  const scores = Object.entries(f.scores ?? {});
  if (scores.length) out.push(put("scores", { s: scores.map(([n, v]) => `${n} ${v}`).join(", ") }));
  for (const d of f.diseases ?? []) out.push(put("disease", { g: f.gene ?? "", d: d.name, c: label(d.class) }));
  if (f.findings) out.push(put("findings", { n: f.findings.fits.length, m: f.findings.total, d: f.findings.disease, l: f.findings.fits.join(", ") }));
  if (f.criteria?.length) out.push(put("criteria", { l: f.criteria.map(c => `${c.criterion} (${label(c.strength)})`).join(", ") }));
  if (f.class) out.push(put("class", { c: label(f.class) }));
  return out.join(" ");
}

/** Criteria that the printed text names but that do not count for the class, for example rejected after the text was written. */
export function criteriaNotCounted(text: string, counted: string[]): string[] {
  const named = text.match(/\b(?:PVS1|PS[1-4]|PM[1-6]|PP[1-5]|BA1|BS[1-4]|BP[1-7])\b/g) ?? [];
  return [...new Set(named)].filter(code => !counted.includes(code));
}
