/** Genes of ClinGen's dosage file (ClinGen_gene_curation_list_GRCh38.tsv) for the laboratory's loss-of-function list.
 *  Score 3: sufficient evidence that losing one copy causes disease. Score 30: gene of a recessive disease. */
export function clinGenLofGenes(text, { recessive = false } = {}) {
  const lines = text.split(/\r?\n/);
  const at = lines.findIndex((line) => line.startsWith("#Gene Symbol\t"));
  if (at < 0) return null;
  const columns = lines[at].slice(1).split("\t");
  const [gene, score, evaluated] = ["Gene Symbol", "Haploinsufficiency Score", "Date Last Evaluated"].map((name) => columns.indexOf(name));
  if (gene < 0 || score < 0) return null;
  const release = (lines.slice(0, at).find((line) => /^#\d{1,2} \w{3},\s?\d{4}/.test(line)) ?? "").slice(1).trim();
  const words = { 3: "haploinsufficiency score 3 (sufficient evidence)", 30: "score 30 (gene of an autosomal recessive disease)" };
  const found = new Map();
  for (const line of lines.slice(at + 1)) {
    const cells = line.split("\t");
    const value = cells[score]?.trim();
    if (value !== "3" && !(recessive && value === "30")) continue;
    const symbol = cells[gene].trim();
    found.set(symbol, {
      gene: symbol,
      basis: `ClinGen Dosage Sensitivity ${words[value]}${cells[evaluated]?.trim() ? `, evaluated ${cells[evaluated].trim()}` : ""}${release ? `, file of ${release}` : ""}`,
      reference: `https://www.ncbi.nlm.nih.gov/projects/dbvar/clingen/clingen_gene.cgi?sym=${encodeURIComponent(symbol)}`,
    });
  }
  return [...found.values()];
}
