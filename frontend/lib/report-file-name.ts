/** The case stands in the name: files called "report-v1 (3).pdf" are sent to the wrong patient. */
export function reportFileName(caseIdentifier?: string | null, version?: number | null): string {
  const id = (caseIdentifier ?? "").replace(/[^\p{L}\p{N}._-]+/gu, "_").replace(/^[._]+|_+$/g, "");
  return `${id || "case"}-report${version ? `-v${version}` : ""}.pdf`;
}
