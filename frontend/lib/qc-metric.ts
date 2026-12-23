import { prettyLabel } from "./api-client";
import type { TranslationKey } from "./messages";

const NAMES: Record<string, TranslationKey> = {
  mean_target_coverage: "qcMetric.mean_target_coverage", mean_coverage: "qcMetric.mean_coverage", mean_genome_coverage: "qcMetric.mean_genome_coverage",
  contamination_pct: "qcMetric.contamination_pct", pct_duplicate_reads: "qcMetric.pct_duplicate_reads",
};

/** A QC metric's name in words; a name the laboratory made up itself is shown as it was written. */
export function qcMetricName(metric: string, t: (key: TranslationKey) => string): string {
  const depth = /^pct_(target|genome)_bases_(\d+)x$/.exec(metric);
  if (depth) return t(depth[1] === "target" ? "qcMetric.pct_target_bases" : "qcMetric.pct_genome_bases").replace("{n}", depth[2]);
  return NAMES[metric] ? t(NAMES[metric]) : prettyLabel(metric);
}
