const CONTEXT_KEYS = [
  "siraloom.case_id",
  "siraloom.case_identifier",
  "siraloom.analysis_id",
];
const AUTH_UID_KEY = "siraloom.auth_uid";

/** Do not render case-scoped workspace data until it belongs to the selection. */
export function isWorkspaceCaseReady(requestedCaseId, loadedCaseId) {
  return !requestedCaseId || requestedCaseId === loadedCaseId;
}

/** Keep analysis-derived pages scoped to the analysis that produced their data. */
export function isWorkspaceAnalysisReady(requestedAnalysisId, loadedAnalysisId) {
  return Boolean(requestedAnalysisId) && requestedAnalysisId === loadedAnalysisId;
}

/** Open a case. The analysis of the case opened before is forgotten: it belongs to another patient. */
export function rememberCase(storage, caseId, identifier, analysisId) {
  if (storage.getItem("siraloom.case_id") !== caseId) {
    storage.removeItem("siraloom.analysis_id");
    storage.removeItem("siraloom.case_identifier");
  }
  storage.setItem("siraloom.case_id", caseId);
  if (identifier) storage.setItem("siraloom.case_identifier", identifier);
  if (analysisId) storage.setItem("siraloom.analysis_id", analysisId);
}

/** The chosen analysis when it belongs to this case, else the newest one of the case, else none. Never one of another patient. */
export function analysisOfCase(storage, caseData) {
  const rows = Array.isArray(caseData?.analyses) ? caseData.analyses : [];
  const stored = storage.getItem("siraloom.analysis_id") ?? "";
  const chosen = String((rows.find((row) => String(row.analysis_id) === stored) ?? rows[0])?.analysis_id ?? "");
  if (chosen) storage.setItem("siraloom.analysis_id", chosen);
  else storage.removeItem("siraloom.analysis_id");
  return chosen;
}

/**
 * The VCF an analysis would use. The file a person has just added is waited for; before, an older one was taken in its
 * place. With files of several people, for example a mother and her child, nothing is chosen for the person.
 */
export function inputFile(artifacts, chosen, awaited) {
  const ready = (row) => row.artifact_type === "VCF" && row.validation_status === "VALID" && row.workflow_eligibility === "SAMPLE_LEVEL";
  if (awaited) return artifacts.some((row) => row.artifact_id === awaited && ready(row)) ? awaited : "";
  if (chosen) return chosen;
  const files = artifacts.filter(ready);
  return new Set(files.map((row) => row.specimen_id ?? "")).size === 1 ? files[0].artifact_id : "";
}

/** Give authenticated workspace trees a distinct lifecycle per Firebase UID. */
export function workspaceIdentityKey(userId) {
  return typeof userId === "string" && userId.trim() ? `user:${userId.trim()}` : "signed-out";
}

/** Keep selected case context within one Firebase identity on this browser. */
export function syncWorkspaceContext(storage, userId) {
  const nextUserId = typeof userId === "string" && userId.trim() ? userId.trim() : null;

  try {
    const previousUserId = storage.getItem(AUTH_UID_KEY);
    if (!nextUserId || (previousUserId && previousUserId !== nextUserId)) {
      for (const key of CONTEXT_KEYS) storage.removeItem(key);
    }

    if (nextUserId) storage.setItem(AUTH_UID_KEY, nextUserId);
    else storage.removeItem(AUTH_UID_KEY);
  } catch {
    // Workspace state is a convenience; storage restrictions must not block auth.
  }
}
