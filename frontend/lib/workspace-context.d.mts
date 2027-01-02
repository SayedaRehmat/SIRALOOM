export function syncWorkspaceContext(
  storage: Pick<Storage, "getItem" | "setItem" | "removeItem">,
  userId: string | null,
): void;
export function isWorkspaceCaseReady(requestedCaseId: string, loadedCaseId: string | null | undefined): boolean;
export function isWorkspaceAnalysisReady(requestedAnalysisId: string, loadedAnalysisId: string | null | undefined): boolean;
export function workspaceIdentityKey(userId: string | null | undefined): string;
export function rememberCase(storage: Pick<Storage, "getItem" | "setItem" | "removeItem">, caseId: string, identifier?: string | null, analysisId?: string | null): void;
export function analysisOfCase(storage: Pick<Storage, "getItem" | "setItem" | "removeItem">, caseData: unknown): string;
export function inputFile(artifacts: Array<{ artifact_id: string; artifact_type: string; validation_status?: string | null; workflow_eligibility?: string | null; specimen_id?: string | null }>, chosen: string, awaited: string): string;
