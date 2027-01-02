import { apiJson } from "./api-client";
import { analysisOfCase } from "./workspace-context.mjs";

/** The analysis to show for the open case, checked with the server. An address kept in the browser can belong to the patient opened before. */
export async function openAnalysis(): Promise<string> {
  const caseId = window.localStorage.getItem("siraloom.case_id") ?? "";
  if (!caseId) return "";
  return analysisOfCase(window.localStorage, await apiJson(`/cases/${caseId}`));
}
