"use client";

import { CasePanels } from "./case-panels";
import { RoleFence } from "./role-fence";
import { SourceUseTable } from "./evidence-facts";
import { refusalText } from "../lib/server-text";
import { reportFileName } from "../lib/report-file-name";
import Link from "next/link";
import { ChangeEvent, FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { getAccessToken } from "../lib/auth-client";
import { API_BASE } from "../lib/api-base";
import { useLanguage } from "../lib/i18n";
import { isWorkspaceCaseReady } from "../lib/workspace-context.mjs";
import { validatedArtifactId } from "../lib/validated-upload.mjs";
import { clearUploadIdempotencyAttempt, getOrCreateUploadIdempotencyAttempt } from "../lib/upload-idempotency.mjs";
import { CHUNKED_UPLOAD_THRESHOLD, uploadCaseFile } from "../lib/chunked-upload";
import { LabStorageImport } from "./lab-storage-import";
import { clearLiteratureSearchAttempt, getOrCreateLiteratureSearchAttempt } from "../lib/literature-search-idempotency.mjs";
import { canFinalizeClinicalReports, canSubmitReportSignout } from "../lib/report-permissions.mjs";
import PhenotypeIntake from "./PhenotypeIntake";
import ClinicalContextIntake from "./ClinicalContextIntake";
import PatientOrder from "./patient-order";
import { CallerAcceptance } from "./caller-acceptance";
import { FindingsNotice } from "./findings-notice";
import { VariantTable } from "./variant-table";
import { CnvCalls } from "./cnv-calls";
import { AddChromosomeResult } from "./chromosomes";
import { AddGeneResult, GeneCopyResult } from "./gene-copies";
import { MitoCalls } from "./mito-calls";
import { AddPgxResult, PgxResult } from "./pharmacogenomics";
import { RearrangementResults } from "./rearrangements";
import { RepeatResults } from "./repeats";
import { uiLocale } from "../lib/locale";

type Step = {
  step_id: string;
  status: string;
  attempt: number;
  last_heartbeat?: string | null;
  duration_seconds?: number | null;
  progress_percent?: number | null;
  error_code?: string | null;
  error_message?: string | null;
  metadata?: Record<string, unknown>;
};

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)} s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`;
  return `${Math.floor(seconds / 3600)} h ${Math.round((seconds % 3600) / 60)} min`;
}

type Variant = {
  variant_id: string;
  genome_build: string;
  chromosome: string;
  position: number;
  reference: string;
  alternate: string;
};

type ReviewBundle = {
  review_status: string;
  classification?: {
    id?: string;
    result?: string;
    state?: string;
    review_status?: string;
    version?: number;
    review_version?: number;
    metadata?: Record<string, unknown>;
  } | null;
  criteria: Array<{
    criterion: string;
    automated_assessment?: Record<string, unknown> | null;
    reviewed_assessment?: Record<string, unknown> | null;
    final_assessment?: Record<string, unknown> | null;
    state: string;
  }>;
  history: Array<{
    sequence_number?: number;
    action_type: string;
    reason: string;
    resulting_version?: number;
    created_at?: string;
  }>;
  variant_context?: {
    gene_disease?: Array<Record<string, unknown>>;
    phenotype_evidence?: Array<Record<string, unknown>>;
    literature?: Array<Record<string, unknown>>;
    functional_computational?: Array<Record<string, unknown>>;
    segregation?: Array<Record<string, unknown>>;
    population_evidence?: Array<Record<string, unknown>>;
    clinical_database?: Array<Record<string, unknown>>;
  };
};

type CaseWorkspace = {
  case_id: string;
  case_identifier: string;
  status: string;
  language: string;
  clinical_context: Record<string, unknown>;
  specimens: Array<Record<string, unknown> & { metadata?: Record<string, unknown> }>;
  analyses: Array<Record<string, unknown>>;
  assays?: Array<{ assay_id: string; name: string; version: string; assay_type: string; has_qc_rules: boolean }>;
};

type NotificationItem = { notification_id: string; notification_type: string; status: string; title: string; body: string; case_id?: string | null; analysis_id?: string | null; candidate_id?: string | null; candidate_status?: string | null; metadata?: Record<string, unknown>; created_at?: string; read_at?: string | null; };
type CaseArtifact = { artifact_id: string; filename: string; artifact_type: string; size_bytes: number; sha256: string; genome_build?: string | null; validation_status?: string | null; workflow_eligibility?: string | null; validation_dispatch_status?: string | null; validation_dispatch_error?: string | null; metadata?: Record<string, unknown>; created_at?: string; specimen_id?: string | null; paired_artifact_id?: string | null; };
type ToolchainProfile = { id: string; bcftools_version: string; htslib_version: string; platform: string; is_default: boolean };

type AuditEvent = {
  event_id: string;
  event_type: string;
  analysis_id?: string | null;
  actor_type?: string;
  actor_id?: string;
  actor_name?: string | null;
  subject_type?: string | null;
  subject_id?: string | null;
  operation?: string | null;
  before_state?: Record<string, unknown> | null;
  after_state?: Record<string, unknown> | null;
  reason?: string | null;
  input_artifacts?: Array<Record<string, unknown>>;
  output_artifacts?: Array<Record<string, unknown>>;
  software?: Record<string, unknown>;
  workflow?: Record<string, unknown>;
  resource_versions?: Record<string, unknown>;
  occurred_at?: string;
};


type VariantDetail = {
  variant: Record<string, unknown>;
  annotations: Array<Record<string, unknown>>;
  population: Array<Record<string, unknown>>;
  evidence: Array<Record<string, unknown>>;
  acmg: Array<Record<string, unknown>>;
  classifications: Array<Record<string, unknown>>;
};

type LiteratureCandidate = {
  evidence_id: string;
  pmid: string;
  title: string;
  citation?: string | null;
  publication_year?: number | null;
  doi?: string | null;
  source_url: string;
  curation_status: string;
};

type LiteratureSearchResult = {
  status: "SUCCESS" | "SUCCESS_NO_MATCH";
  gene_symbol: string;
  candidates: LiteratureCandidate[];
  interpretation: string;
};



const steps = [
  ["validate_input", "workflow.inputValidation"],
  ["normalize", "workflow.normalization"],
  ["annotate", "workflow.annotation"],
  ["population", "workflow.population"],
  ["build_evidence", "workflow.evidence"],
  ["acmg_assessment", "workflow.acmg"],
  ["review", "workflow.humanReview"],
  ["reportability", "workflow.reportability"],
  ["report", "workflow.report"],
  ["export_provenance", "workflow.caseHistory"],
] as const;

class ApiRequestError extends Error {
  readonly status: number;
  readonly code?: string;

  constructor(status: number, message: string, code?: string) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = code;
  }
}

async function apiFetch(path: string, init?: RequestInit) {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      // JSON bodies need their content type, or the API cannot parse them (the analysis
      // cancel request failed with "Input should be a valid dictionary").
      ...(typeof init?.body === "string" ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers ?? {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!response.ok) {
    const detail = typeof body === "object" && body && "detail" in body
      ? (body as { detail: unknown }).detail
      : undefined;
    const detailObject = detail && typeof detail === "object"
      ? detail as Record<string, unknown>
      : null;
    const code = typeof detailObject?.code === "string" ? detailObject.code : undefined;
    throw new ApiRequestError(response.status, refusalText(body, response.status), code);
  }
  return body as any;
}

function statusTone(status: string) {
  if (["SUCCEEDED", "FINAL", "APPROVED", "COMPLETED"].includes(status)) return "success";
  if (["FAILED", "BLOCKED", "CANCELLED", "RESOURCE_FAILURE"].includes(status)) return "danger";
  if (["RUNNING", "QUEUED", "RETRYING", "IN_REVIEW", "PENDING"].includes(status)) return "active";
  return "neutral";
}

function formatBytes(value?: number) {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return "—";
  if (value < 1024) return `${value} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let amount = value / 1024;
  let index = 0;
  while (amount >= 1024 && index < units.length - 1) { amount /= 1024; index += 1; }
  return `${amount.toFixed(amount >= 100 ? 0 : amount >= 10 ? 1 : 2)} ${units[index]}`;
}

function formatDate(value?: string | null) {
  if (!value) return "—";
  return new Date(value).toLocaleString(uiLocale());
}

function collectAnnotatedGeneSymbols(value: unknown): string[] {
  const symbols = new Set<string>();
  const visit = (item: unknown) => {
    if (Array.isArray(item)) {
      item.forEach(visit);
      return;
    }
    if (!item || typeof item !== "object") return;
    for (const [key, nested] of Object.entries(item)) {
      if (["gene_symbol", "gene_name", "symbol"].includes(key.toLowerCase()) && typeof nested === "string") {
        const symbol = nested.trim();
        if (/^[A-Za-z0-9][A-Za-z0-9_.-]{0,30}$/.test(symbol)) symbols.add(symbol.toUpperCase());
      }
      if (nested && typeof nested === "object") visit(nested);
    }
  };
  visit(value);
  return Array.from(symbols).sort();
}

function nextActionHref(nextStep?: string | null) {
  if (nextStep === "review" || nextStep === "HUMAN_REVIEW_REQUIRED") return "/app/review";
  if (nextStep === "reportability" || nextStep === "report_finalization" || nextStep === "REPORTABILITY_REQUIRED") return "/app/reports";
  if (
    nextStep === "VALID_VCF_REQUIRED" ||
    nextStep === "SUPPORTED_INPUT_REQUIRED"
  ) return "/app/cases";
  if (
    nextStep === "REFERENCE_REQUIRED" ||
    nextStep === "REFERENCE_PACKAGE_REQUIRED" ||
    nextStep === "REFERENCE_PACKAGE_NOT_FOUND" ||
    nextStep === "ANNOTATION_PROVIDER_REQUIRED" ||
    nextStep === "POPULATION_RESOURCE_REQUIRED" ||
    nextStep === "RESOURCE_REQUIRED"
  ) return "/app/resources";
  return null;
}


export type WorkspaceView = "all" | "clinical" | "analysis" | "variants" | "report";

// What needs a decision first: proposals and open questions, then decided ones, then criteria that do not apply.
const criterionRank = (state: string) => ({ PROPOSED: 0, ACCEPTED: 1, MODIFIED: 1, REQUIRES_REVIEW: 2, REJECTED: 3 } as Record<string, number>)[state] ?? 4;
const linkedEvidence = (item: any): string[] => {
  for (const assessment of [item?.reviewed_assessment, item?.automated_assessment]) {
    if (Array.isArray(assessment?.evidence_ids) && assessment.evidence_ids.length) return assessment.evidence_ids as string[];
  }
  return [];
};

/** The kinds of analysis: version of the program and, where only one fits, the data profile. */
const LANES = { "variant-v1": { version: "2.1", profile: null }, "cnv-v1": { version: "1", profile: "CNV_GRCh38_STANDARD" }, "mito-v1": { version: "1", profile: "MITO_GRCh38_STANDARD" }, "repeats-v1": { version: "1", profile: "REPEATS_GRCh38_STANDARD" }, "rearrangements-v1": { version: "1", profile: "REARRANGEMENTS_GRCh38_STANDARD" } } as const;

export default function Workspace({ view = "all" }: { view?: WorkspaceView }) {
  const show = (...views: WorkspaceView[]) => view === "all" || views.includes(view);
  const { label: prettyStatus, say } = useLanguage();
  const { language, t } = useLanguage();
  const [caseId, setCaseId] = useState("");
  const [caseIdentifier, setCaseIdentifier] = useState("");
  const [caseWorkspace, setCaseWorkspace] = useState<CaseWorkspace | null>(null);
  const [caseLoadError, setCaseLoadError] = useState("");
  const [caseLoadAttempt, setCaseLoadAttempt] = useState(0);
  const caseIdRef = useRef("");
  const [specimenIdentifier, setSpecimenIdentifier] = useState("");
  const [specimenType, setSpecimenType] = useState("Blood");
  const [vcfSampleName, setVcfSampleName] = useState("");
  const [selectedSpecimenId, setSelectedSpecimenId] = useState("");
  const [startAgain, setStartAgain] = useState(false);
  useEffect(() => { setStartAgain(new URLSearchParams(window.location.search).has("start")); }, []);
  const [genomeBuild, setGenomeBuild] = useState("GRCh38");
  const [resourceProfileId, setResourceProfileId] = useState("");   // empty until a person or the order has chosen
  const [toolchainProfileId, setToolchainProfileId] = useState("");
  const [cnvOffered, setCnvOffered] = useState(false);
  const [analysisKind, setAnalysisKind] = useState<keyof typeof LANES>("variant-v1");
  const [mitoOffered, setMitoOffered] = useState(false);
  const [repeatsOffered, setRepeatsOffered] = useState(false);
  const [rearrangementsOffered, setRearrangementsOffered] = useState(false);
  useEffect(() => { apiFetch("/rearrangements/availability").then((a: any) => setRearrangementsOffered(Boolean(a?.turned_on && a?.licensed))).catch(() => setRearrangementsOffered(false)); }, []);
  useEffect(() => { apiFetch("/repeats/availability").then((a: any) => setRepeatsOffered(Boolean(a?.turned_on && a?.licensed))).catch(() => setRepeatsOffered(false)); }, []);
  useEffect(() => { apiFetch("/mito/availability").then((a: any) => setMitoOffered(Boolean(a?.turned_on && a?.licensed))).catch(() => setMitoOffered(false)); }, []);
  useEffect(() => { apiFetch("/cnv/availability").then((a: any) => setCnvOffered(Boolean(a?.turned_on && a?.licensed))).catch(() => setCnvOffered(false)); }, []);
  const [toolchainProfiles, setToolchainProfiles] = useState<ToolchainProfile[]>([]);
  const [toolchainProfilesUnavailable, setToolchainProfilesUnavailable] = useState(false);
  const selectedToolchain = toolchainProfiles.find((profile) => profile.id === toolchainProfileId) ?? toolchainProfiles.find((profile) => profile.is_default);
  const [assayId, setAssayId] = useState<string | null>(null);   // null: the limits that belong to the test
  const [preflightResult, setPreflightResult] = useState<any>(null);
  const [indication, setIndication] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [artifactId, setArtifactId] = useState("");
  const [caseArtifacts, setCaseArtifacts] = useState<CaseArtifact[]>([]);
  const [analysisId, setAnalysisId] = useState("");
  const [analysis, setAnalysis] = useState<any>(null);
  const [reportRefresh, setReportRefresh] = useState(0);
  const [selectedVariantId, setSelectedVariantId] = useState("");
  const [variantDetail, setVariantDetail] = useState<VariantDetail | null>(null);
  const [literatureGene, setLiteratureGene] = useState("");
  const [literatureResult, setLiteratureResult] = useState<LiteratureSearchResult | null>(null);
  const [literatureBusy, setLiteratureBusy] = useState(false);
  const literatureSearchKeyRef = useRef<{ key: string; storageKey: string; fingerprint: string } | null>(null);
  const [review, setReview] = useState<ReviewBundle | null>(null);
  // Set when the review bundle is refused (no reviewer role or no review grant on the case),
  // so the workspace says why instead of implying interpretation is still running.
  const [reviewDenied, setReviewDenied] = useState(false);
  const [reportId, setReportId] = useState("");
  const [report, setReport] = useState<any>(null);
  const [reportSignoutReason, setReportSignoutReason] = useState("");
  const [sessionRole, setSessionRole] = useState<string | null>(null);
  const [sessionRoleResolved, setSessionRoleResolved] = useState(false);
  const [exportId, setExportId] = useState("");
  const [exportStatus, setExportStatus] = useState("");
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [expandedAuditId, setExpandedAuditId] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);
  const [connection, setConnection] = useState<"checking" | "online" | "offline">("checking");
  const [message, setMessage] = useState("");
  const messageBox = useRef<HTMLDivElement>(null);
  // The buttons stand far below on long tabs: the answer must be seen without scrolling back.
  useEffect(() => { if (message) messageBox.current?.scrollIntoView({ block: "center", behavior: "smooth" }); }, [message]);
  const [reviewReason, setReviewReason] = useState("");
  const [interpretationText, setInterpretationText] = useState("");
  const [gateStepId, setGateStepId] = useState("");
  const [gateDecision, setGateDecision] = useState<"ACCEPT" | "OVERRIDE" | "REQUEST_MORE_EVIDENCE" | "REJECT_AND_RETRY">("ACCEPT");
  const [gateReason, setGateReason] = useState("");
  const [gateInputsChanged, setGateInputsChanged] = useState(false);
  const [pollingEpoch, setPollingEpoch] = useState(0);
  const [criterionReasons, setCriterionReasons] = useState<Record<string, string>>({});
  const [criterionEvidence, setCriterionEvidence] = useState<Record<string, string>>({});
  const [ownEvidence, setOwnEvidence] = useState({ type: "LITERATURE", source: "", statement: "" });
  const [criterionStrengths, setCriterionStrengths] = useState<Record<string, string>>({});
  const [manualClassificationResult, setManualClassificationResult] = useState("VUS");
  const [manualClassificationReason, setManualClassificationReason] = useState("");
  const [manualClassificationEvidenceId, setManualClassificationEvidenceId] = useState("");
  const [expandedEvidence, setExpandedEvidence] = useState<string | null>(null);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  caseIdRef.current = caseId;

  const currentStepIndex = useMemo(() => {
    const stepsFromApi: Step[] = analysis?.steps ?? [];
    let last = -1;
    steps.forEach(([id], index) => {
      const current = stepsFromApi.find((step) => step.step_id === id);
      if (current && ["SUCCEEDED", "RUNNING", "REQUIRES_REVIEW", "FAILED", "BLOCKED", "RESOURCE_FAILURE"].includes(current.status)) last = index;
    });
    return last;
  }, [analysis]);

  const waitingGates = useMemo(() => ((analysis?.steps as Step[] | undefined) ?? []).filter(step => step.status === "REQUIRES_REVIEW" && step.step_id !== "export_provenance"), [analysis]); // that one closes by signing the report

  const capacityPreflight = preflightResult?.capacity_preflight ?? analysis?.capacity_preflight;

  const resourceStageReadiness = useMemo(() => ((analysis?.steps as Step[] | undefined) ?? []).flatMap(step => {
    const raw = step.metadata?.resource_readiness;
    if (!raw || typeof raw !== "object") return [];
    const readiness = raw as Record<string, any>;
    return [{ step_id: step.step_id, status: String(readiness.status ?? "UNKNOWN"), issues: Array.isArray(readiness.issues) ? readiness.issues : [], selected: Array.isArray(readiness.selected) ? readiness.selected : [] }];
  }), [analysis]);

  const preflightIssues = useMemo(() => {
    const fromStart = preflightResult?.resource_issues;
    if (Array.isArray(fromStart) && fromStart.length) return fromStart;
    const found = new Map<string, any>();
    for (const stage of resourceStageReadiness) for (const issue of stage.issues) found.set(`${issue.capability}:${issue.code}`, issue);
    return Array.from(found.values());
  }, [preflightResult, resourceStageReadiness]);

  const stepStatusSignature = useMemo(() => ((analysis?.steps as Step[] | undefined) ?? []).map(step => `${step.step_id}:${step.status}:${step.attempt}`).join("|"), [analysis]);
  const manualClassificationEvidence = useMemo(() => {
    const context = review?.variant_context;
    const groups = [
      ...(context?.gene_disease ?? []),
      ...(context?.phenotype_evidence ?? []),
      ...(context?.literature ?? []),
      ...(context?.functional_computational ?? []),
      ...(context?.segregation ?? []),
      ...(context?.population_evidence ?? []),
      ...(context?.clinical_database ?? []),
    ];
    const unique = new Map<string, Record<string, unknown>>();
    for (const item of groups) {
      const id = typeof item.id === "string" ? item.id : "";
      if (id) unique.set(id, item);
    }
    return Array.from(unique.values());
  }, [review]);


  const annotationProgress = useMemo(() => {
    const annotation = (analysis?.steps as Step[] | undefined)?.find((step) => step.step_id === "annotate");
    const batches = annotation?.metadata?.batches;
    if (!batches || typeof batches !== "object") return null;
    const values = Object.values(batches as Record<string, unknown>).filter((value): value is Record<string, unknown> => !!value && typeof value === "object");
    const completed = values.filter((value) => value.status === "SUCCEEDED").length;
    return { completed, total: values.length };
  }, [analysis]);

  const annotatedGeneSymbols = useMemo(
    () => collectAnnotatedGeneSymbols(variantDetail?.annotations ?? []),
    [variantDetail],
  );

  useEffect(() => {
    if (!annotatedGeneSymbols.length) {
      setLiteratureGene("");
      return;
    }
    setLiteratureGene((current) => annotatedGeneSymbols.includes(current) ? current : annotatedGeneSymbols[0]);
  }, [selectedVariantId, annotatedGeneSymbols]);

  useEffect(() => {
    setLiteratureResult(null);
    literatureSearchKeyRef.current = null;
  }, [selectedVariantId]);

  useEffect(() => {
    const queryCase = new URLSearchParams(window.location.search).get("case") ?? "";
    const storedCase = queryCase || window.localStorage.getItem("siraloom.case_id") || "";
    const storedAnalysis = window.localStorage.getItem("siraloom.analysis_id") ?? "";
    const storedCaseIdentifier = window.localStorage.getItem("siraloom.case_identifier") ?? "";
    if (queryCase) window.localStorage.setItem("siraloom.case_id", queryCase);
    if (storedCase) {
      setCaseId(storedCase);
    } else if (storedAnalysis) {
      // An analysis-only deep link remains supported, but the case is authoritative
      // once a case context exists. The case effect below will reconcile the ID.
      setAnalysisId(storedAnalysis);
    }
    if (storedCaseIdentifier) setCaseIdentifier(storedCaseIdentifier);
    apiFetch("/health")
      .then(() => setConnection("online"))
      .catch(() => setConnection("offline"));
  }, []);

  useEffect(() => {
    let active = true;
    apiFetch("/auth/session")
      .then((session) => {
        if (active) setSessionRole(typeof session?.role === "string" ? session.role : null);
      })
      .catch(() => {
        if (active) setSessionRole(null);
      })
      .finally(() => {
        if (active) setSessionRoleResolved(true);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!sessionRoleResolved || !sessionRole) return;
    let active = true;
    apiFetch("/toolchain-profiles")
      .then((profiles) => {
        if (!active) return;
        const available = Array.isArray(profiles) ? profiles as ToolchainProfile[] : [];
        setToolchainProfiles(available);
        setToolchainProfileId((current) => (
          available.some((profile) => profile.id === current)
            ? current
            : available.find((profile) => profile.is_default)?.id ?? ""
        ));
        setToolchainProfilesUnavailable(available.length === 0);
      })
      .catch(() => { if (active) setToolchainProfilesUnavailable(true); });
    return () => { active = false; };
  }, [sessionRole, sessionRoleResolved]);

  const refreshCaseArtifacts = useCallback(async () => {
    if (!caseId) return;
    try {
      const rows = await apiFetch(`/cases/${caseId}/artifacts`);
      if (caseIdRef.current === caseId) setCaseArtifacts(Array.isArray(rows) ? rows : []);
    } catch (error) {
      if (caseIdRef.current === caseId) setMessage(error instanceof Error ? error.message : t("workspace.errorLoadCase"));
    }
  }, [caseId, t]);

  useEffect(() => { void refreshCaseArtifacts(); }, [refreshCaseArtifacts, stepStatusSignature]);

  const hasPendingArtifactValidation = caseArtifacts.some(
    (artifact) => artifact.validation_status === "PENDING" && artifact.validation_dispatch_status !== "FAILED",
  );

  useEffect(() => {
    if (!hasPendingArtifactValidation) return;
    const timer = setInterval(() => { void refreshCaseArtifacts(); }, 2000);
    return () => clearInterval(timer);
  }, [hasPendingArtifactValidation, refreshCaseArtifacts]);

  useEffect(() => {
    if (artifactId) return;
    const validatedPrimary = caseArtifacts.find(
      (artifact) => artifact.artifact_type === "VCF" && artifact.validation_status === "VALID" && artifact.workflow_eligibility === "SAMPLE_LEVEL",
    );
    if (validatedPrimary) setArtifactId(validatedPrimary.artifact_id);
  }, [artifactId, caseArtifacts]);


  useEffect(() => {
    if (!caseId) return;
    let cancelled = false;
    setCaseLoadError("");
    setCaseWorkspace(null);
    setAnalysisId("");
    setAnalysis(null);
    setSelectedVariantId("");
    setVariantDetail(null);
    setReview(null);
    setReviewDenied(false);
    setReportId("");
    setReport(null);
    setExportId("");
    setExportStatus("");
    setAuditEvents([]);
    setCaseArtifacts([]);
    setArtifactId("");
    setSelectedSpecimenId("");
    setPreflightResult(null);
    setMessage("");
    const loadCase = async () => {
      try {
        const data = await apiFetch(`/cases/${caseId}`);
        if (cancelled) return;
        setCaseWorkspace(data);
        setCaseIdentifier(String(data?.case_identifier ?? ""));
        window.localStorage.setItem("siraloom.case_identifier", String(data?.case_identifier ?? ""));
        const specimens = Array.isArray(data?.specimens) ? data.specimens : [];
        const assays = Array.isArray(data?.assays) ? data.assays : [];
        setAssayId(null); setResourceProfileId("");
        // A case deep-link must not retain a specimen or input artifact from the previously open case.
        setSelectedSpecimenId(specimens.length ? String(specimens[0].specimen_id) : "");
        setArtifactId("");
        const indicationValue = data?.clinical_context?.indication;
        if (typeof indicationValue === "string") setIndication(indicationValue);
        // The test ordered through the LIMS decides the analysis profile; the laboratory can still change it.
        const orderedProfile = data?.clinical_context?.lims_order?.mapping?.resource_profile_id;
        if (typeof orderedProfile === "string" && orderedProfile) { setResourceProfileId(orderedProfile); setGenomeBuild(orderedProfile.includes("GRCh37") ? "GRCh37" : "GRCh38"); }

        // The selected case is authoritative. Preserve an explicitly selected
        // analysis only when it belongs to this case; otherwise fall back to latest.
        const availableAnalyses = Array.isArray(data?.analyses) ? data.analyses : [];
        const requestedAnalysisId = window.localStorage.getItem("siraloom.analysis_id") ?? "";
        const selectedAnalysis = availableAnalyses.find((item: any) => String(item.analysis_id) === requestedAnalysisId)
          ?? availableAnalyses[0]
          ?? null;
        if (selectedAnalysis?.analysis_id) {
          const nextAnalysisId = String(selectedAnalysis.analysis_id);
          setAnalysisId(nextAnalysisId);
          window.localStorage.setItem("siraloom.analysis_id", nextAnalysisId);
        } else {
          setAnalysisId("");
          window.localStorage.removeItem("siraloom.analysis_id");
        }
      } catch (error) {
        if (cancelled) return;
        setCaseLoadError(error instanceof Error ? error.message : t("workspace.errorLoadCase"));
        setMessage(error instanceof Error ? error.message : t("workspace.errorLoadCase"));
      }
    };
    loadCase();
    return () => { cancelled = true; };
  }, [caseId, caseLoadAttempt, t]);

  // One server-filtered page at a time (the complete report of an exome is ~60 MB).
  const fetchVariantPage = useCallback(async ({ view, gene, maxAf, offset, limit }: { view: string; gene: string; maxAf: string; offset: number; limit: number }) => {
    const query = new URLSearchParams({ view, gene, offset: String(offset), limit: String(limit) });
    const af = Number(maxAf);
    if (maxAf !== "" && Number.isFinite(af) && af >= 0 && af <= 1) query.set("max_af", String(af));
    const data = await apiFetch(`/analyses/${analysisId}/variant-table?${query.toString()}`);
    return { total: Number(data.total ?? 0), variants: data.variants ?? [] };
  }, [analysisId]);

  useEffect(() => {
    if (!analysisId || !caseId) return;
    let cancelled = false;
    const loadAudit = async () => {
      try {
        const events = await apiFetch(`/cases/${caseId}/audit`);
        if (!cancelled) setAuditEvents(events);
      } catch {
        // Audit view is observational; analysis state remains authoritative.
      }
    };
    loadAudit();
    const timer = setInterval(loadAudit, 4000);
    return () => { cancelled = true; clearInterval(timer); };
  }, [caseId, analysisId]);

  useEffect(() => {
    if (!analysisId) return;
    let cancelled = false;
    const poll = async () => {
      try {
        const next = await apiFetch(`/analyses/${analysisId}`);
        if (cancelled) return;
        setAnalysis(next);
        setConnection("online");
        const terminal = ["SUCCEEDED", "FAILED", "BLOCKED", "CANCELLED", "REQUIRES_REVIEW", "RESOURCE_FAILURE"].includes(next.status);
        if (terminal && pollingRef.current) {
          clearInterval(pollingRef.current);
          pollingRef.current = null;
        }
      } catch (error) {
        if (cancelled) return;
        setConnection("offline");
        setMessage(`${t("workspace.backendReconnectingPrefix")}${error instanceof Error ? error.message : t("workspace.connectionUnavailable")}`);
      }
    };
    poll();
    pollingRef.current = setInterval(poll, 2000);
    return () => {
      cancelled = true;
      if (pollingRef.current) clearInterval(pollingRef.current);
      pollingRef.current = null;
    };
  }, [analysisId, selectedVariantId, pollingEpoch]);

  useEffect(() => {
    if (!exportId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setInterval> | null = null;
    const pollExport = async () => {
      try {
        const result = await apiFetch(`/exports/${exportId}`);
        if (cancelled) return;
        setExportStatus(result.status);
        if (["SUCCEEDED", "FAILED", "CANCELLED"].includes(result.status) && timer) {
          clearInterval(timer);
          timer = null;
        }
      } catch (error) {
        if (cancelled) return;
        setMessage(error instanceof Error ? error.message : t("workspace.errorExportState"));
      }
    };
    pollExport();
    timer = setInterval(pollExport, 2000);
    return () => { cancelled = true; if (timer) clearInterval(timer); };
  }, [exportId]);

  useEffect(() => {
    if (!analysisId || !selectedVariantId) return;
    let cancelled = false;
    const load = async () => {
      try {
        const [detail, reviewBundle] = await Promise.all([
          apiFetch(`/variants/${selectedVariantId}?analysis_id=${analysisId}`),
          apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review`).then(
            (bundle) => ({ bundle, denied: false }),
            (error) => ({ bundle: null, denied: error instanceof ApiRequestError && [403, 404].includes(error.status) }),
          ),
        ]);
        if (cancelled) return;
        setVariantDetail(detail);
        setReview(reviewBundle.bundle);
        setReviewDenied(reviewBundle.denied);
      } catch (error) {
        if (cancelled) return;
        setMessage(error instanceof Error ? error.message : t("workspace.errorVariantDetails"));
      }
    };
    load();
    return () => { cancelled = true; };
  }, [analysisId, selectedVariantId]);

  const loadNotifications = async () => {
    try {
      const data = await apiFetch("/notifications");
      setNotifications(Array.isArray(data) ? data : []);
    } catch {
      // Notification polling is observational; workflow state remains authoritative.
    }
  };

  useEffect(() => {
    let cancelled = false;
    const refresh = async () => {
      try {
        const data = await apiFetch("/notifications");
        if (!cancelled) setNotifications(Array.isArray(data) ? data : []);
      } catch {
        // Notifications are durable advisory state; a temporary read failure
        // must not alter or mask the authoritative analysis workflow state.
      }
    };
    refresh();
    const timer = setInterval(refresh, 15000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const [reanalysisWhy, setReanalysisWhy] = useState("");
  const requestReanalysis = async () => {
    if (!analysisId || analysis?.status !== "SUCCEEDED") return;
    setBusy(true);
    setMessage("");
    try {
      const result = await apiFetch(`/analyses/${analysisId}/reanalysis`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          reason: reanalysisWhy.trim() || t("workspace.reanalysisReason"),
        }),
      });
      setReanalysisWhy("");
      setAnalysisId(result.analysis_id);
      window.localStorage.setItem("siraloom.analysis_id", result.analysis_id); window.dispatchEvent(new Event("siraloom-case"));
      setMessage(`${t("workspace.reanalysisQueued")} · v${result.analysis_version}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.reanalysisFailed"));
    } finally {
      setBusy(false);
    }
  };

  const executeCandidateReanalysis = async (item: NotificationItem) => {
    if (!item.candidate_id) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await apiFetch(`/reanalysis/candidates/${item.candidate_id}/execute`, {
        method: "POST",
      });
      setAnalysisId(result.analysis_id);
      window.localStorage.setItem("siraloom.analysis_id", result.analysis_id); window.dispatchEvent(new Event("siraloom-case"));
      await markNotificationRead(item.notification_id);
      setMessage(`${t("workspace.reanalysisQueued")} · v${result.analysis_version}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.changeAwareFailed"));
    } finally {
      setBusy(false);
    }
  };

  const markNotificationRead = async (notificationId: string) => {
    try {
      await apiFetch(`/notifications/${notificationId}/read`, { method: "POST" });
      setNotifications((current) => current.map((item) => item.notification_id === notificationId ? { ...item, status: "READ" } : item));
    } catch {
      // Keep the notification visible if the read operation fails.
    }
  };

  const createCase = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const result = await apiFetch("/cases", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          case_identifier: caseIdentifier.trim(),
          language,
          clinical_context: { indication: indication.trim() },
        }),
      });
      setCaseId(result.case_id);
      window.localStorage.setItem("siraloom.case_id", result.case_id);
      window.localStorage.setItem("siraloom.case_identifier", result.case_identifier);
      setMessage(result.created ? t("workspace.caseCreated") : t("workspace.caseLoaded"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.caseCreationFailed"));
    } finally {
      setBusy(false);
    }
  };

  const registerSpecimen = async () => {
    if (!caseId || !specimenIdentifier.trim() || !vcfSampleName.trim()) {
      setMessage(t("workspace.caseSpecimenRequired"));
      return;
    }
    setBusy(true);
    try {
      const next = await apiFetch(`/cases/${caseId}/specimens`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ specimen_identifier: specimenIdentifier.trim(), specimen_type: specimenType, vcf_sample_name: vcfSampleName.trim() }),
      });
      const refreshed = await apiFetch(`/cases/${caseId}`);
      setCaseWorkspace(refreshed);
      setSelectedSpecimenId(String(next.specimen_id));
      setSpecimenIdentifier("");
      setVcfSampleName("");
      setMessage(t("workspace.specimenRegistered"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.specimenRegistrationFailed"));
    } finally {
      setBusy(false);
    }
  };

  const uploadFile = async () => {
    if (!caseId || !file) {
      setMessage(t("workspace.caseAndVcfFirst"));
      return;
    }
    setBusy(true);
    setMessage("");
    let uploadAttempt: Awaited<ReturnType<typeof getOrCreateUploadIdempotencyAttempt>> | null = null;
    try {
      uploadAttempt = await getOrCreateUploadIdempotencyAttempt(
        window.sessionStorage,
        { file, caseId, specimenId: selectedSpecimenId, genomeBuild },
        () => crypto.randomUUID(),
      );
      const result = await uploadCaseFile(
        apiFetch,
        caseId,
        file,
        { specimen_id: selectedSpecimenId, genome_build: genomeBuild },
        { "Idempotency-Key": uploadAttempt.key },
        (sent, total) => {
          if (total > CHUNKED_UPLOAD_THRESHOLD) setMessage(`${t("workspace.uploading")} ${Math.floor((sent / total) * 100)}%`);
        },
      );
      const validatedId = validatedArtifactId(result);
      const siteLevelOnly = result?.workflow_eligibility === "SITE_LEVEL_ONLY";
      setArtifactId(siteLevelOnly ? "" : validatedId);
      await refreshCaseArtifacts();
      clearUploadIdempotencyAttempt(window.sessionStorage, uploadAttempt);
      const warnings = Array.isArray(result.validation?.warnings) ? result.validation.warnings.join(" ") : "";
      if (result.validation_status === "PENDING") {
        setMessage(`${t("workspace.inputRegisteredPrefix")} · ${t("workspace.validationStatus")}: ${t("workspace.queued")}`);
      } else if (siteLevelOnly) {
        setMessage(`${t("workspace.inputRegisteredPrefix")}${result.sha256}${warnings ? ` · ${warnings}` : ""}`);
      } else if (!validatedId) {
        const validationErrors = Array.isArray(result.validation?.errors) ? result.validation.errors.join(" ") : "";
        setMessage(`${t("workspace.inputValidationFailedPrefix")}${validationErrors}`);
      } else {
        setMessage(`${t("workspace.inputRegisteredPrefix")}${result.sha256}${warnings ? ` · ${warnings}` : ""}`);
      }
    } catch (error) {
      if (
        uploadAttempt &&
        error instanceof ApiRequestError &&
        error.code === "IDEMPOTENCY_KEY_REUSED"
      ) {
        // The server rejected a metadata-colliding/different-byte retry. Clear
        // only this exact attempt so the next explicit user retry gets a new key.
        clearUploadIdempotencyAttempt(window.sessionStorage, uploadAttempt);
      }
      setMessage(error instanceof Error ? error.message : t("workspace.uploadFailed"));
    } finally {
      setBusy(false);
    }
  };

  const downloadAuthenticated = async (path: string, filename: string) => {
    try {
      const token = await getAccessToken();
      const response = await fetch(`${API_BASE}${path}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!response.ok) {
        const body = await response.text();
        let parsed: any = null;
        try { parsed = body ? JSON.parse(body) : null; } catch {}
        throw new Error(refusalText(parsed, response.status));
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
      return true;
    } catch (error) {
      setMessage(error instanceof Error ? `${t("workspace.downloadFailed")} ${say(error.message)}` : t("workspace.downloadFailed"));
      return false;
    }
  };

  const createAndStart = async () => {
    if (!caseId || !artifactId) {
      setMessage(t("workspace.caseVcfRequired"));
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      const created = await apiFetch(`/cases/${caseId}/analyses`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          input_artifact_id: artifactId,
          assay_id: usedAssayId || null,
          analysis_type: "VARIANT_INTERPRETATION",
          workflow_id: usedKind,
          workflow_version: LANES[usedKind].version,
          reference_build: fileBuild,
          resource_profile_id: LANES[usedKind].profile ?? fileProfile,
          ...(toolchainProfileId ? { toolchain_profile_id: toolchainProfileId } : {}),
        }),
      });
      setAnalysisId(created.analysis_id);
      window.localStorage.setItem("siraloom.analysis_id", created.analysis_id);
      window.dispatchEvent(new Event("siraloom-case"));
      const started = await apiFetch(`/analyses/${created.analysis_id}/start`, { method: "POST" });
      setPreflightResult(started);
      const current = await apiFetch(`/analyses/${created.analysis_id}`);
      setAnalysis(current);
      setPollingEpoch(epoch => epoch + 1);
      if (started.status === "BLOCKED" || started.resource_plan_status === "BLOCKED") {
        const issueText = (started.resource_issues ?? []).map((issue: any) => say(issue.message)).join(" · ");
        setMessage(issueText ? `${t("workspace.preflightBlocked")}: ${issueText}` : t("workspace.preflightBlocked"));
      } else {
        setMessage(t("workspace.analysisQueued"));
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.analysisStartFailed"));
    } finally {
      setBusy(false);
    }
  };

  const resumeAnalysis = async () => {
    if (!analysisId) return;
    setBusy(true);
    try {
      const started = await apiFetch(`/analyses/${analysisId}/start`, { method: "POST" });
      setPreflightResult(started);
      setAnalysis(await apiFetch(`/analyses/${analysisId}`));
      setPollingEpoch(epoch => epoch + 1);
      if (started.status === "BLOCKED" || started.resource_plan_status === "BLOCKED") {
        const issueText = (started.resource_issues ?? []).map((issue: any) => say(issue.message)).join(" · ");
        setMessage(issueText ? `${t("workspace.preflightBlocked")}: ${issueText}` : t("workspace.preflightBlocked"));
      } else {
        setMessage(t("workspace.analysisResumed"));
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.analysisStartFailed"));
    } finally {
      setBusy(false);
    }
  };

  const cancelAnalysis = async () => {
    if (!analysisId) return;
    const reason = window.prompt(t("workspace.cancelReasonPrompt"));
    if (!reason || reason.trim().length < 3) return;
    setBusy(true);
    try {
      const result = await apiFetch(`/analyses/${analysisId}/cancel`, { method: "POST", body: JSON.stringify({ reason: reason.trim() }) });
      setAnalysis(await apiFetch(`/analyses/${analysisId}`));
      setMessage(result.status === "CANCEL_REQUESTED" ? t("workspace.cancelRequested") : t("workspace.analysisCancelled"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.analysisCancelFailed"));
    } finally {
      setBusy(false);
    }
  };

  const startReview = async () => {
    if (!analysisId || !selectedVariantId) return;
    try {
      await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review/start`, { method: "POST" });
      const next = await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review`); setReportRefresh((n) => n + 1);
      setReview(next);
      setMessage(t("workspace.reviewStarted"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.reviewStartFailed"));
    }
  };

  // The search that stores its answer needs a PubMed entry among the reference data; without one its button could only refuse.
  const [pubmedReady, setPubmedReady] = useState(false);
  useEffect(() => { if (show("variants")) apiFetch("/resources").then((rows: any) => setPubmedReady(Array.isArray(rows) && rows.some(r => String(r.provider ?? "").toUpperCase() === "PUBMED"))).catch(() => undefined); }, []);
  const searchLiterature = async () => {
    if (!analysisId || !selectedVariantId || !annotatedGeneSymbols.includes(literatureGene)) return;
    setLiteratureBusy(true);
    setLiteratureResult(null);
    setMessage("");
    try {
      literatureSearchKeyRef.current ??= await getOrCreateLiteratureSearchAttempt(
        window.sessionStorage,
        { analysisId, variantId: selectedVariantId, geneSymbol: literatureGene },
        () => `pubmed-${crypto.randomUUID()}`,
      );
      const result = await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/literature-search`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": literatureSearchKeyRef.current.key,
        },
        body: JSON.stringify({ gene_symbol: literatureGene }),
      }) as LiteratureSearchResult;
      setLiteratureResult(result);
      const detail = await apiFetch(`/variants/${selectedVariantId}?analysis_id=${analysisId}`);
      setVariantDetail(detail);
      setMessage(result.status === "SUCCESS_NO_MATCH" ? t("workspace.pubmedNoMatch") : t("workspace.pubmedRetrieved"));
      clearLiteratureSearchAttempt(window.sessionStorage, literatureSearchKeyRef.current);
      literatureSearchKeyRef.current = null;
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.pubmedFailed"));
    } finally {
      setLiteratureBusy(false);
    }
  };

  const proposeManualClassification = async () => {
    if (!analysisId || !selectedVariantId || !manualClassificationReason.trim() || !manualClassificationEvidenceId) {
      setMessage(t("workspace.manualClassificationEvidenceRequired"));
      return;
    }
    setBusy(true);
    setMessage("");
    try {
      await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/classification/manual`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          result: manualClassificationResult,
          reason: manualClassificationReason.trim(),
          evidence_ids: [manualClassificationEvidenceId],
        }),
      });
      const next = await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review`); setReportRefresh((n) => n + 1);
      setReview(next);
      setManualClassificationReason("");
      setManualClassificationEvidenceId("");
      setMessage(t("workspace.manualClassificationSaved"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.manualClassificationFailed"));
    } finally {
      setBusy(false);
    }
  };

  // Entries belong to one variant: nothing typed for one variant may be applied to the next.
  useEffect(() => {
    setCriterionStrengths({}); setCriterionReasons({}); setCriterionEvidence({});
    setOwnEvidence({ type: "LITERATURE", source: "", statement: "" });
  }, [analysisId, selectedVariantId]);

  const addOwnEvidence = async () => {
    if (!analysisId || !selectedVariantId || !ownEvidence.source.trim() || !ownEvidence.statement.trim()) return;
    try {
      const pmid = ownEvidence.source.match(/^(?:PMID:?\s*)?(\d{4,9})$/i)?.[1];
      await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/context-evidence`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ evidence_type: ownEvidence.type, source_name: pmid ? `PMID:${pmid}` : ownEvidence.source.trim(),
          statement: ownEvidence.statement.trim(), payload: pmid ? { pmid } : {} }),
      });
      setOwnEvidence((current) => ({ ...current, source: "", statement: "" }));
      setReview(await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review`));
      setMessage(t("workspace.ownEvidenceSaved"));
    } catch (error) { setMessage(error instanceof Error ? error.message : String(error)); }
  };

  const reviewCriterion = async (criterion: string, decision: "ACCEPT" | "REJECT") => {
    const current = review?.criteria.find((item) => item.criterion === criterion);
    const expectedVersion = Number((current as any)?.review_version ?? 0);
    const strength = criterionStrengths[criterion] ?? String(current?.automated_assessment?.strength ?? "");
    const criterionReason = criterionReasons[criterion] ?? "";
    const linked = linkedEvidence(current);
    const evidenceIds = linked.length ? linked : criterionEvidence[criterion] ? [criterionEvidence[criterion]] : [];
    if (!analysisId || !selectedVariantId || !criterionReason.trim() || (decision === "ACCEPT" && !strength) || (decision === "ACCEPT" && !evidenceIds.length)) {
      setMessage(!criterionReason.trim() ? t("workspace.reviewReasonRequired") : !strength ? t("review.strengthRequired") : t("review.evidenceRequired"));
      return;
    }
    try {
      await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/acmg/${criterion}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          decision,
          strength: decision === "ACCEPT" ? strength : null,
          reason: criterionReason.trim(),
          evidence_ids: evidenceIds,
          expected_version: expectedVersion,
        }),
      });
      const next = await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review`); setReportRefresh((n) => n + 1);
      setReview(next);
      setCriterionReasons((current) => ({ ...current, [criterion]: "" }));
      setMessage(`${criterion} · ${t("workspace.criterionSaved")}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.criterionReviewFailed"));
    }
  };

  const requestMoreEvidence = async () => {
    const version = Number(review?.classification?.review_version ?? 0);
    if (!analysisId || !selectedVariantId || !reviewReason.trim()) {
      setMessage(t("workspace.reasonRequired"));
      return;
    }
    try {
      await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review/more-evidence`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expected_version: version, reason: reviewReason.trim() }),
      });
      const next = await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review`); setReportRefresh((n) => n + 1);
      setReview(next);
      setReviewReason("");
      setMessage(t("workspace.moreEvidenceRequested"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.moreEvidenceFailed"));
    }
  };

  const approve = async () => {
    const version = Number(review?.classification?.review_version ?? 0);
    if (!analysisId || !selectedVariantId || !reviewReason.trim()) {
      setMessage(t("workspace.approvalReasonRequired"));
      return;
    }
    try {
      await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expected_version: version, reason: reviewReason.trim(), interpretation: interpretationText.trim() || null }),
      });
      const next = await apiFetch(`/analyses/${analysisId}/variants/${selectedVariantId}/review`); setReportRefresh((n) => n + 1);
      setReview(next);
      setReviewReason("");
      setInterpretationText("");
      setMessage(t("workspace.classificationApproved"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.approvalFailed"));
    }
  };

  // The Report tab shows the signed report of the analysis, or its newest draft, also after the page was opened again.
  const reportView = show("report");
  useEffect(() => {
    if (!analysisId || !reportView) return;
    let cancelled = false;
    setReportId("");
    setReport(null);
    (async () => {
      try {
        const list = await apiFetch(`/analyses/${analysisId}/reports`);
        const items: any[] = Array.isArray(list?.items) ? list.items : [];
        const chosen = items.find((item) => item.status === "FINAL") ?? items[0];
        if (!chosen || cancelled) return;
        const full = await apiFetch(`/reports/${chosen.report_id}`);
        if (cancelled) return;
        setReportId(chosen.report_id);
        setReport(full);
        setReportSignoutReason(full.signout_reason ?? "");
      } catch (error) {
        if (!cancelled) setMessage(error instanceof Error ? error.message : t("workspace.reportRefreshFailed"));
      }
    })();
    return () => { cancelled = true; };
  }, [analysisId, reportView]);

  const generateReport = async () => {
    if (!analysisId) return;
    setBusy(true);
    try {
      const result = await apiFetch(`/analyses/${analysisId}/reports`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ report_type: "CLINICAL_INTERPRETATION", language, include_full_evidence: false }),
      });
      setReportId(result.report_id);
      setReportSignoutReason("");
      const next = await apiFetch(`/reports/${result.report_id}`);
      setReport(next);
      setMessage(`${t("workspace.reportDraftGenerated")} · v${result.version}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.reportGenerationFailed"));
    } finally {
      setBusy(false);
    }
  };

  const finalize = async () => {
    if (!reportId || !report) return;
    if (!canSubmitReportSignout(sessionRole, reportSignoutReason)) {
      if (!canFinalizeClinicalReports(sessionRole)) {
        setMessage(t("workspace.reportSignoutRoleHelp"));
        return;
      }
      setMessage(t("workspace.reportSignoutReasonRequired"));
      return;
    }
    setBusy(true);
    try {
      const finalized = await apiFetch(`/reports/${reportId}/finalize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expected_version: report.version, reason: reportSignoutReason.trim() }),
      });
      setReport((current: any) => current ? { ...current, status: finalized.status ?? "FINAL", approved_at: finalized.approved_at ?? current.approved_at } : current);
      try {
        const next = await apiFetch(`/reports/${reportId}`);
        setReport(next);
        setReportSignoutReason(next.signout_reason ?? reportSignoutReason.trim());
        setMessage(t("workspace.reportFinalized"));
      } catch {
        setMessage(t("workspace.reportRefreshFailed"));
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.reportFinalizationFailed"));
    } finally {
      setBusy(false);
    }
  };

  const exportHistory = async () => {
    if (!caseId) return;
    try {
      const result = await apiFetch(`/cases/${caseId}/exports`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ include_artifacts: true, include_reports: true, include_evidence: true, include_audit: true, include_provenance: true }),
      });
      setExportId(result.export_id);
      setMessage(t("workspace.exportQueued"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.exportFailed"));
    }
  };

  const resolveGate = async () => {
    const gate = waitingGates.find(step => step.step_id === gateStepId);
    if (!analysisId || !gate || !gateReason.trim()) {
      setMessage(t("workspace.reasonRequired"));
      return;
    }
    if (gateDecision === "REJECT_AND_RETRY" && !gateInputsChanged) {
      setMessage(t("workspace.gateRetryNeedsChange"));
      return;
    }
    setBusy(true);
    try {
      const result = await apiFetch(`/analyses/${analysisId}/workflow/${encodeURIComponent(gate.step_id)}/human-gate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision: gateDecision, reason: gateReason.trim(), expected_attempt: gate.attempt, inputs_changed: gateInputsChanged }),
      });
      setMessage(result.workflow_resume_queued ? t("workspace.gateResolved") : gateDecision === "REQUEST_MORE_EVIDENCE" ? t("workspace.moreEvidenceRequested") : t("workspace.gateResolved"));
      setGateReason("");
      setGateInputsChanged(false);
      setGateStepId("");
      const refreshed = await apiFetch(`/analyses/${analysisId}`);
      setAnalysis(refreshed);
      setPollingEpoch(epoch => epoch + 1);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : t("workspace.analysisStartFailed"));
    } finally {
      setBusy(false);
    }
  };

  const handleFile = (event: ChangeEvent<HTMLInputElement>) => {
    setFile(event.target.files?.[0] ?? null);
    setArtifactId("");
  };

  // Only what concerns the case on this page: a button here must never act on another patient's case.
  const caseNotices = notifications.filter(item => item.candidate_id && item.case_id === caseId && item.candidate_status === "PENDING");
  const noticeRow = (item: NotificationItem) => {
    const affected = item.metadata?.earliest_affected_step;
    return (
      <div key={item.notification_id} className="keyline">
        <div>
          <strong>{say(item.title)}</strong>
          <div>{say(item.body)}</div>
          {typeof affected === "string" && <small>{String(t("workspace.reanalysisAffected"))}: {prettyStatus(affected)}</small>}
          <small>{typeof affected === "string" && " · "}{formatDate(item.created_at)}</small>
        </div>
        <div className="actions-row">
          {item.candidate_id && (
            <RoleFence quiet><button className="primary" onClick={() => executeCandidateReanalysis(item)} disabled={busy}>
              {t("workspace.reanalysisRequest")}
            </button></RoleFence>
          )}
          {item.status === "UNREAD" && (
            <button className="secondary" onClick={() => markNotificationRead(item.notification_id)} disabled={busy}>
              {t("workspace.markRead")}
            </button>
          )}
        </div>
      </div>
    );
  };
  // What the laboratory delivered and what it signs come first; the files SIRALOOM makes on the way are folded.
  const isWorkingFile = (a: CaseArtifact) => !["VCF", "GENE_RESULT", "CHROMOSOME_RESULT", "PGX_RESULT"].includes(a.artifact_type) && !/report/i.test(a.artifact_type) && !a.validation_dispatch_status;
  const fileRow = (artifact: CaseArtifact) => <article className="artifact-row" key={artifact.artifact_id}>
    <div className="artifact-main"><strong>{artifact.filename}</strong><span>{prettyStatus(artifact.artifact_type)} · {formatBytes(artifact.size_bytes)} · {artifact.genome_build ?? "—"}</span>
      <small>{artifact.validation_dispatch_status ? `${t("workspace.validationStatus")}: ${prettyStatus(artifact.validation_status ?? "UNKNOWN")} · ` : ""}{t("workspace.createdAt")}: {formatDate(artifact.created_at)}</small>
      {artifact.validation_dispatch_status === "FAILED" && artifact.validation_dispatch_error && <small className="notice error-notice">{artifact.validation_dispatch_error}</small>}
      <details><summary>{t("workspace.technicalDetails")}</summary><code>{artifact.sha256}</code>{artifact.metadata && <pre>{JSON.stringify(artifact.metadata, null, 2)}</pre>}</details></div>
    <div className="artifact-actions"><button type="button" className="secondary small" onClick={() => void downloadAuthenticated(`/artifacts/${artifact.artifact_id}/download`, artifact.filename)}>{t("workspace.downloadArtifact")}</button></div>
  </article>;
  const filesToAccept = caseArtifacts.filter(item => item.artifact_type === "VCF" && item.workflow_eligibility === "REVIEW_REQUIRED");
  const inputFiles = caseArtifacts.filter(item => item.artifact_type === "VCF" && item.validation_status === "VALID" && item.workflow_eligibility === "SAMPLE_LEVEL");
  // The file says which genome version it holds (GRCh37 uploads are moved to GRCh38); a person cannot choose another one here.
  const fileBuild = String(inputFiles.find(item => item.artifact_id === artifactId)?.genome_build ?? "GRCh38");
  const usedKind = fileBuild === "GRCh38" && ({ "variant-v1": true, "cnv-v1": cnvOffered, "mito-v1": mitoOffered, "repeats-v1": repeatsOffered, "rearrangements-v1": rearrangementsOffered })[analysisKind] ? analysisKind : "variant-v1";
  // Nobody has chosen the test yet: a file with more than a million variants is a genome, and its quality limits are those of a genome.
  const fileRecords = Number((inputFiles.find(item => item.artifact_id === artifactId)?.metadata as any)?.validation?.record_count ?? 0);
  const fileProfile = fileBuild === "GRCh37" ? "WES_GRCh37_STANDARD" : (resourceProfileId || (fileRecords > 1_000_000 ? "WGS_GRCh38_STANDARD" : "")) === "WGS_GRCh38_STANDARD" ? "WGS_GRCh38_STANDARD" : "WES_GRCh38_STANDARD";
  const withLimits = (caseWorkspace?.assays ?? []).filter((assay) => assay.has_qc_rules);
  const usedAssayId = assayId ?? withLimits.find((assay) => assay.assay_type === (fileProfile.startsWith("WGS") ? "WGS" : "WES"))?.assay_id ?? withLimits[0]?.assay_id ?? "";
  const caseContextReady = isWorkspaceCaseReady(caseId, caseWorkspace?.case_id);
  if (caseId && !caseContextReady) {
    return (
      <div className="shell">
        <header className="topbar">
          <div>
            <div className="eyebrow">{t("workspace.eyebrow")}</div>
            <h1>SIRALOOM <span>{t("workspace.productName")}</span></h1>
          </div>
          <div className="connection"><span className={`dot ${connection}`} />{connection === "online" ? t("workspace.backendConnected") : connection === "checking" ? t("workspace.checkingBackend") : t("workspace.reconnecting")}</div>
        </header>
        <section className="panel" role={caseLoadError ? "alert" : "status"} aria-live="polite">
          <p>{caseLoadError || t("workspace.loading")}</p>
          {caseLoadError && <button type="button" className="secondary" onClick={() => { setCaseLoadError(""); setCaseLoadAttempt(attempt => attempt + 1); }}>{t("cases.refresh")}</button>}
        </section>
      </div>
    );
  }

  return (
    <div className="shell">
      {view === "all" && <><header className="topbar">
        <div>
          <div className="eyebrow">{t("workspace.eyebrow")}</div>
          <h1>SIRALOOM <span>{t("workspace.productName")}</span></h1>
          <p className="subtitle">{t("workspace.subtitle")}</p>
        </div>
        <div className="connection"><span className={`dot ${connection}`} />{connection === "online" ? t("workspace.backendConnected") : connection === "checking" ? t("workspace.checkingBackend") : t("workspace.reconnecting")}</div>
      </header>

      <section className="hero-grid">
        <div className="hero-card">
          <div className="hero-kicker">{t("workspace.service")}</div>
          <h2>{t("workspace.title")}</h2>
          <p>{t("workspace.lead")}</p>
        </div>
        <div className="metric-card"><span>{t("workspace.pipeline")}</span><strong>{analysis?.status ? prettyStatus(analysis.status) : t("workspace.ready")}</strong></div>
        <div className="metric-card"><span>{t("workflow.case")}</span><strong>{caseIdentifier || t("workspace.notSelected")}</strong></div>
      </section>

      <nav className="workspace-section-nav" aria-label={t("workspace.title")}>
        <a href="#case-intake">{t("workspace.caseSection")}</a>
        <a href="#clinical-context-intake">{t("workspace.navClinicalContext")}</a>
        <a href="#clinical-phenotype-intake">{t("workspace.navPhenotypes")}</a>
        <a href="#analysis-workflow">{t("workspace.executionSection")}</a>
        <a href="#artifacts">{t("workspace.files")}</a>
        <a href="#variants">{t("workspace.interpretationSection")}</a>
        <a href="#variant-export">{t("workspace.completeReport")}</a>
        <a href="#evidence">{t("workspace.evidenceSection")}</a>
        <a href="#review">{t("workspace.reviewSection")}</a>
        <a href="#report">{t("workspace.reportSection")}</a>
        <a href="#audit">{t("workspace.auditSection")}</a>
      </nav></>}

      {message && <div ref={messageBox} className="notice" role="status">{message}</div>}

      {show("analysis") && caseNotices.length > 0 && (
        <section className="panel">
          <div className="panel-head">
            <div><div className="section-kicker">{t("workspace.reanalysisTitle")}</div><h3>{t("workspace.reanalysisNotification")}</h3></div>
            <span className="badge neutral">{caseNotices.length}</span>
          </div>
          <div className="stack">{noticeRow(caseNotices[0])}</div>
          {caseNotices.length > 1 && <details><summary>{t("workspace.reanalysisEarlier")} ({caseNotices.length - 1})</summary>
            <p className="muted">{t("workspace.reanalysisCoversAll")}</p>
            <div className="stack">{caseNotices.slice(1).map(noticeRow)}</div></details>}
        </section>
      )}

      {show("analysis") && analysis?.status === "SUCCEEDED" && (
        <section className="panel">
          <div className="panel-head">
            <div><div className="section-kicker">{t("workspace.reanalysisTitle")}</div><h3>{t("workspace.reanalysisTitle")}</h3></div>
            <span className="badge success">{t("workspace.analysisVersion")} v{String(analysis?.analysis_version ?? "1")}</span>
          </div>
          <p>{t("workspace.reanalysisLead")}</p>
          <label>{t("workspace.reanalysisWhy")}<input value={reanalysisWhy} maxLength={2000} onChange={e => setReanalysisWhy(e.target.value)} placeholder={t("workspace.reanalysisWhyPlaceholder")}/></label>
          <RoleFence><button className="primary" onClick={requestReanalysis} disabled={busy}>{t("workspace.reanalysisRequest")}</button></RoleFence>
        </section>
      )}

      {show("clinical") && caseId && <RoleFence><PatientOrder caseId={caseId} apiFetch={apiFetch} />
        <ClinicalContextIntake caseId={caseId} apiFetch={apiFetch} />
        <PhenotypeIntake caseId={caseId} apiFetch={apiFetch} /></RoleFence>}

      {show("analysis") && <section id="case-intake" className={view === "all" ? "workspace-grid" : `workspace-grid case-tab-grid ${analysisId ? "one-column" : ""}`}>
        {view === "all" && <aside className="panel case-panel">
          <div className="panel-head"><div><div className="section-kicker">{t("workspace.caseSection")}</div><h3>{t("workspace.startCase")}</h3></div><span className={`badge ${statusTone(caseId ? "SUCCEEDED" : "READY")}`}>{caseId ? t("workspace.created") : t("workspace.new")}</span></div>
          <form onSubmit={createCase} className="stack">
            <label>{t("workspace.caseIdentifier")}<input value={caseIdentifier} onChange={(e: ChangeEvent<HTMLInputElement>) => setCaseIdentifier(e.target.value)} placeholder="LVP-2026-000184" required /></label>
            <label>{t("workspace.clinicalIndication")}<input value={indication} onChange={(e: ChangeEvent<HTMLInputElement>) => setIndication(e.target.value)} placeholder={t("workspace.indicationPlaceholder")} /></label>
            <button className="primary" disabled={busy || !caseIdentifier.trim()}>{caseId ? t("workspace.loadCase") : t("workspace.createCase")}</button>
          </form>
          {caseId && <div className="keyline"><span>{t("workspace.caseId")}</span><code>{caseId}</code></div>}
          {caseId && <div className="case-context">
            <div className="section-kicker">{t("workspace.specimenSection")}</div>
            <div className="specimen-form"><input value={specimenIdentifier} onChange={(e) => setSpecimenIdentifier(e.target.value)} placeholder={t("workspace.specimenId")} /><input value={vcfSampleName} onChange={(e) => setVcfSampleName(e.target.value)} placeholder={t("workspace.vcfSampleName")} /><select value={specimenType} onChange={(e) => setSpecimenType(e.target.value)}><option>{t("workspace.blood")}</option><option>{t("workspace.saliva")}</option><option>{t("workspace.buccal")}</option><option>{t("workspace.other")}</option></select><button className="secondary" onClick={registerSpecimen} disabled={busy || !specimenIdentifier.trim() || !vcfSampleName.trim()}>{t("workspace.registerSpecimen")}</button></div>
            {caseWorkspace?.specimens?.map((specimen, index) => {
              const id = String(specimen.specimen_id ?? "");
              const selected = id && id === selectedSpecimenId;
              return (
                <button
                  type="button"
                  key={id || index}
                  className={`keyline specimen-row ${selected ? "selected-mini" : ""}`}
                  onClick={() => id && setSelectedSpecimenId(id)}
                >
                  <span>{specimen.specimen_type ? prettyStatus(String(specimen.specimen_type)) : "—"}</span>
                  <strong>{String(specimen.specimen_identifier ?? "—")}{selected ? ` · ${t("workspace.selected")}` : ""}{` · ${t("workspace.vcfSampleName")}: ${String(specimen.metadata?.vcf_sample_name ?? t("workspace.sampleNameUnavailable"))}`}</strong>
                </button>
              );
            })}
          </div>}
        </aside>}

        <details className="panel input-panel" open={!analysisId || startAgain}><summary>{t(analysisId ? "workspace.anotherFile" : "workspace.startHere")}</summary><RoleFence>
          {filesToAccept.map(item => <CallerAcceptance key={item.artifact_id} artifact={item} onDone={() => refreshCaseArtifacts()} />)}
          <label>{t("workspace.fileToAnalyse")}
            <select value={artifactId} onChange={(e) => setArtifactId(e.target.value)}>
              <option value="">{inputFiles.length ? t("workspace.selectFile") : filesToAccept.length ? t("workspace.fileToAccept") : t("workspace.noFileYet")}</option>
              {inputFiles.map(item => <option key={item.artifact_id} value={item.artifact_id}>{`\u2068${item.filename}\u2069 · ${item.genome_build ?? "—"} · \u2068${formatDate(item.created_at)}\u2069`}</option>)}
            </select>
          </label>
          <label>{t("workspace.vcfSpecimenOptional")}
            <select value={selectedSpecimenId} onChange={(e) => setSelectedSpecimenId(e.target.value)}>
              <option value="">{t("workspace.selectSpecimen")}</option>
              {caseWorkspace?.specimens?.map((specimen, index) => (
                <option key={String(specimen.specimen_id ?? index)} value={String(specimen.specimen_id ?? "")}>
                  {String(specimen.specimen_identifier ?? "Specimen")} ({specimen.specimen_type ? prettyStatus(String(specimen.specimen_type)) : "—"}) · {String(specimen.metadata?.vcf_sample_name ?? t("workspace.sampleNameUnavailable"))}
                </option>
              ))}
            </select>
          </label>
          {(cnvOffered || mitoOffered || repeatsOffered || rearrangementsOffered) && fileBuild === "GRCh38" && <label>{t("cnv.kind")}
            <select value={analysisKind} onChange={(e) => setAnalysisKind(e.target.value as typeof analysisKind)}>
              <option value="variant-v1">{t("cnv.kindSmall")}</option>{cnvOffered && <option value="cnv-v1">{t("cnv.kindCnv")}</option>}{mitoOffered && <option value="mito-v1">{t("mito.kind")}</option>}{repeatsOffered && <option value="repeats-v1">{t("repeats.kind")}</option>}{rearrangementsOffered && <option value="rearrangements-v1">{t("rearrangements.kind")}</option>}
            </select>
            {usedKind === "cnv-v1" && <small>{t("cnv.kindHelp")}</small>}{usedKind === "mito-v1" && <small>{t("mito.kindHelp")}</small>}{usedKind === "repeats-v1" && <small>{t("repeats.kindHelp")}</small>}{usedKind === "rearrangements-v1" && <small>{t("rearrangements.kindHelp")}</small>}
          </label>}
          {usedKind === "variant-v1" && <label>{t("workspace.analysisProfile")}
            <select value={fileProfile} onChange={(e) => setResourceProfileId(e.target.value)}>
              {fileBuild === "GRCh37" ? <option value="WES_GRCh37_STANDARD">{t("workspace.profileWes37")}</option> : <>
                <option value="WES_GRCh38_STANDARD">{t("workspace.profileWes38")}</option>
                <option value="WGS_GRCh38_STANDARD">{t("workspace.profileWgs38")}</option></>}
            </select>
          </label>}
          <div className="pipeline-summary">
            <span className="field-label">{t("workspace.pipeline")}</span>
            <strong>{t("workspace.pipelineName")}</strong>
            <small>{t("workspace.pipelineValidated")}</small>
            <details>
              <summary>{t("workspace.technicalDetails")}</summary>
              {toolchainProfiles.length > 1 ? (
                <label>{t("workspace.toolchainProfile")}
                  <select value={toolchainProfileId} onChange={(event) => setToolchainProfileId(event.target.value)}>
                    {toolchainProfiles.map((profile) => (
                      <option key={profile.id} value={profile.id}>
                        {profile.id} · BCFtools {profile.bcftools_version} / HTSlib {profile.htslib_version}{profile.is_default ? ` · ${t("workspace.toolchainDefault")}` : ""}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                <small>{t("workspace.toolchainProfile")}: {selectedToolchain
                  ? `${selectedToolchain.id} · BCFtools ${selectedToolchain.bcftools_version} / HTSlib ${selectedToolchain.htslib_version} · ${selectedToolchain.platform}`
                  : t("workspace.toolchainDefault")}</small>
              )}
              {toolchainProfilesUnavailable && <small>{t("workspace.toolchainUnavailable")}</small>}
            </details>
          </div>
          <p className="field-fact"><span>{t("workspace.referenceGenome")}</span> <strong><bdi>{fileBuild}</bdi></strong> <small>{t("workspace.fromFile")}</small></p>
          <label>{t("workspace.assayProfile")}
            <select value={usedAssayId} onChange={(event) => setAssayId(event.target.value)}>
              <option value="">{t("workspace.noClinicalAssay")}</option>
              {withLimits.map((assay) => (
                <option key={assay.assay_id} value={assay.assay_id}>
                  {assay.name} · {assay.assay_type} · {/^v/i.test(assay.version) ? assay.version : `v${assay.version}`}
                </option>
              ))}
            </select>
            {!usedAssayId && <small>{t("workspace.assayQcGateNotice")}</small>}
          </label>
          {caseId && <CasePanels caseId={caseId} />}
          <div className="actions-row">
            {caseId && <FindingsNotice caseId={caseId} />}
            <button className="primary" onClick={createAndStart} disabled={busy || !caseId || !artifactId}>{t("workspace.startAnalysis")}</button>
          </div>
          {caseId && <AddGeneResult caseId={caseId} specimenId={selectedSpecimenId} assayId={usedAssayId} disabled={busy} onStarted={(id) => { window.localStorage.setItem("siraloom.analysis_id", id); window.location.reload(); }} />}
          {caseId && <AddChromosomeResult caseId={caseId} specimenId={selectedSpecimenId} assayId={usedAssayId} disabled={busy} onStarted={(id) => { window.localStorage.setItem("siraloom.analysis_id", id); window.location.reload(); }} />}
          {caseId && <AddPgxResult caseId={caseId} specimenId={selectedSpecimenId} assayId={usedAssayId} disabled={busy} onStarted={(id) => { window.localStorage.setItem("siraloom.analysis_id", id); window.location.reload(); }} />}
          <details open={!inputFiles.length}><summary>{t(caseArtifacts.some(item => item.artifact_type === "VCF") ? "workspace.addFile" : "workspace.addFirstFile")}</summary>
          <label>{t("workspace.fileMadeWith")}
            <select value={genomeBuild} onChange={(e) => setGenomeBuild(e.target.value)}>
              <option value="GRCh38">GRCh38</option>
              <option value="GRCh37">GRCh37</option>
            </select>
            {genomeBuild === "GRCh37" && <small>{t("cases.build37Help")}</small>}
          </label>
          <div className="dropzone">
            <div className="drop-icon">VCF</div>
            <div><strong>{file?.name ?? t("workspace.chooseVcf")}</strong></div>
            <label className="secondary file-button">{t("workspace.choose")}<input type="file" accept=".vcf,.vcf.gz,.vcf.bgz" onChange={handleFile} hidden /></label>
          </div>
          <div className="actions-row">
            <button className="secondary" onClick={uploadFile} disabled={busy || !caseId || !file}>{t("workspace.registerInput")}</button>
          </div>
          {caseId && <LabStorageImport
            apiFetch={apiFetch}
            caseId={caseId}
            fields={{ specimen_id: selectedSpecimenId, genome_build: genomeBuild }}
            disabled={busy}
            onImported={async (result) => {
              setArtifactId(result?.workflow_eligibility === "SITE_LEVEL_ONLY" ? "" : validatedArtifactId(result));
              await refreshCaseArtifacts();
              setMessage(`${t("workspace.inputRegisteredPrefix")} · ${t("workspace.validationStatus")}: ${t("workspace.queued")}`);
            }}
          />}
          </details>
        </RoleFence></details>

        <section id="analysis-workflow" className="panel workflow-panel">
          <div className="panel-head"><div><div className="section-kicker">{t("workspace.executionSection")}</div><h3>{t("workspace.durableWorkflow")}</h3></div><div className="panel-actions">{analysis?.status && <span className={`badge ${statusTone(analysis.status)}`}>{prettyStatus(analysis.status)}</span>}{analysisId && ["CREATED", "QUEUED", "RUNNING", "BLOCKED", "REQUIRES_REVIEW"].includes(String(analysis?.status)) && <button type="button" className="secondary" disabled={busy} onClick={cancelAnalysis}>{t("workspace.cancelAnalysis")}</button>}{analysisId && ["FAILED", "RESOURCE_FAILURE", "BLOCKED"].includes(String(analysis?.status)) && <button type="button" className="primary" disabled={busy} onClick={resumeAnalysis} title={t("workspace.resumeAnalysisHelp")}>{t("workspace.resumeAnalysis")}</button>}</div></div>
          <div className="timeline">
            {steps.map(([id, label], index) => {
              const step = (analysis?.steps as Step[] | undefined)?.find((item) => item.step_id === id);
              const status = step?.status ?? (index <= currentStepIndex ? "SUCCEEDED" : "PENDING");
              const all = (analysis?.steps as Step[] | undefined) ?? [];
              // Between two steps of a genome all its variants are registered: up to 15 minutes in which no step is marked as running.
              const preparing = analysis?.status === "RUNNING" && status === "PENDING" && !all.some((item) => item.status === "RUNNING")
                && all.find((item) => item.status === "PENDING")?.step_id === id;
              return <div key={id} className={`timeline-row ${statusTone(status)} ${index === currentStepIndex ? "current" : ""}`}>
                <div className="timeline-mark">{status === "SUCCEEDED" ? "✓" : status === "FAILED" || status === "BLOCKED" ? "!" : index === currentStepIndex ? "•" : "○"}</div>
                <div className="timeline-label"><strong>{t(label)}</strong><span>{id === "export_provenance" && status === "REQUIRES_REVIEW" ? t("workspace.waitsForSignature") : preparing ? t("workspace.preparingStep") : prettyStatus(status)}{step?.attempt ? ` · ${t("workspace.attempt")} ${step.attempt}` : ""}{typeof step?.progress_percent === "number" ? ` · ${t("workspace.stepProgress").replace("{n}", String(step.progress_percent))}` : ""}{typeof step?.duration_seconds === "number" ? ` · ${formatDuration(step.duration_seconds)}` : ""}{(() => { const scope = step?.metadata?.candidate_scope as { in_scope?: number; total_variants?: number } | undefined; return scope && typeof scope.in_scope === "number" ? ` · ${scope.in_scope.toLocaleString(uiLocale())} / ${(scope.total_variants ?? 0).toLocaleString(uiLocale())} ${t("workspace.candidatesInScope")}` : ""; })()}</span>{step?.error_message && <small className={["SUCCEEDED", "SKIPPED"].includes(status) ? "step-note" : undefined}>{say(step.error_message)}</small>}
                {step?.metadata && (id === "validate_input" || id === "normalize") && Object.keys(step.metadata).length > 0 && (
                  <details className="workflow-step-details">
                    <summary>{t("workflow.stageDetails")}</summary>
                    <pre className="audit-json">{JSON.stringify(step.metadata, null, 2)}</pre>
                  </details>
                )}</div>
              </div>;
            })}
          </div>
          {waitingGates.length > 0 && <div className="workflow-gate-panel">
            <div className="panel-head"><div><div className="section-kicker">{t("workspace.gateRequired")}</div><h4>{waitingGates.length} {t("workspace.gateRequired")}</h4></div><span className="badge active">{t("workspace.humanActionRequired")}</span></div>
            <div className="workflow-gate-list">{waitingGates.map(gate => <button type="button" key={gate.step_id} className={`workflow-gate-chip ${gateStepId === gate.step_id ? "selected" : ""}`} onClick={() => setGateStepId(gate.step_id)}><strong>{prettyStatus(gate.step_id)}</strong><span>{t("workspace.attempt")} {gate.attempt}</span></button>)}</div>
            {gateStepId && waitingGates.some(gate => gate.step_id === gateStepId) && <div className="workflow-gate-form">
              <label>{t("workspace.gateDecision")}<select value={gateDecision} onChange={e => setGateDecision(e.target.value as typeof gateDecision)}><option value="ACCEPT">{t("workspace.gateAccept")}</option><option value="OVERRIDE">{t("workspace.gateOverride")}</option><option value="REQUEST_MORE_EVIDENCE">{t("workspace.gateMoreEvidence")}</option><option value="REJECT_AND_RETRY">{t("workspace.gateRetry")}</option></select></label>
              <label>{t("workspace.gateReason")}<textarea rows={3} value={gateReason} onChange={e => setGateReason(e.target.value)} required /></label>
              {gateDecision === "REJECT_AND_RETRY" && <label className="workflow-gate-checkbox"><input type="checkbox" checked={gateInputsChanged} onChange={e => setGateInputsChanged(e.target.checked)} />{t("workspace.gateInputsChanged")}</label>}
              <button type="button" className="primary" disabled={busy || !gateReason.trim()} onClick={() => void resolveGate()}>{busy ? t("workspace.loading") : t("workspace.gateSubmit")}</button>
            </div>}
          </div>}
          {(preflightResult || capacityPreflight || resourceStageReadiness.length > 0) && <div className="preflight-panel">
            <div className="panel-head"><div><div className="section-kicker">{t("workspace.preflightTitle")}</div><h4>{prettyStatus(preflightResult?.resource_plan_status ?? preflightResult?.status ?? (resourceStageReadiness.some(stage => stage.status === "BLOCKED") ? "BLOCKED" : "READY"))}</h4></div><span className={`badge ${preflightResult?.status === "BLOCKED" || resourceStageReadiness.some(stage => stage.status === "BLOCKED") ? "danger" : "neutral"}`}>{preflightResult?.status === "BLOCKED" || resourceStageReadiness.some(stage => stage.status === "BLOCKED") ? t("workspace.preflightBlocked") : t("workspace.preflightReady")}</span></div>
            {capacityPreflight && <div className="capacity-preflight">
              <div className="capacity-preflight-heading"><strong>{t("workspace.capacityPreflight")}</strong><span className={`badge ${capacityPreflight.status === "BLOCKED" ? "danger" : capacityPreflight.status === "READY" ? "success" : "neutral"}`}>{prettyStatus(capacityPreflight.status)}</span></div>
              <div className="capacity-preflight-summary"><span>{t("workspace.inputSize")}: <strong>{formatBytes(capacityPreflight.input_size_bytes)}</strong></span><span>{t("workspace.capacityEstimate")}: <strong>{formatBytes(capacityPreflight.estimated_required_bytes)}</strong></span></div>
              {capacityPreflight.status === "NOT_CONFIGURED" && <p className="muted">{t("workspace.capacityNotConfigured")}</p>}
              {(capacityPreflight.roots ?? []).map((root: any) => <div className="capacity-root-row" key={root.label}><strong>{prettyStatus(root.label)}</strong><span>{t("workspace.availableStorage")}: {formatBytes(root.free_bytes)} / {t("workspace.totalStorage")}: {formatBytes(root.total_bytes)}</span><small>{t("workspace.estimatedForStep")}: {formatBytes(root.estimated_required_bytes)}</small>{root.error_message && <small className="preflight-stage-issue">{root.error_message}</small>}</div>)}
              {(capacityPreflight.issues ?? []).map((issue: any, index: number) => <p className="preflight-stage-issue" key={`${issue.code ?? "capacity"}-${index}`}>{issue.code}: {say(issue.message)}</p>)}
              <p className="capacity-reservation-note">{t("workspace.capacityReservationNotProvided")}</p>
            </div>}
            {preflightIssues.length ? <div className="preflight-issues"><strong>{t("workspace.preflightIssues")}</strong>{preflightIssues.map((issue: any, index: number) => <div className="preflight-issue" key={`${issue.capability ?? "resource"}-${issue.code ?? index}`}><b>{issue.capability ?? t("workspace.resource")}{issue.required ? ` · ${t("workspace.required")}` : ""}</b><span>{issue.message ?? issue.code ?? t("workspace.preflightIssues")}</span>{issue.code && <small>{issue.code}</small>}</div>)}</div> : <p className="muted">{t("workspace.preflightNoIssues")}</p>}
            {resourceStageReadiness.length > 0 && <details className="preflight-details"><summary>{t("workspace.preflightDetails")}</summary>{resourceStageReadiness.map(stage => <div className="preflight-stage" key={stage.step_id}><strong>{prettyStatus(stage.step_id)}</strong><span className={`badge ${stage.status === "BLOCKED" ? "danger" : "neutral"}`}>{prettyStatus(stage.status)}</span>{stage.selected.map((resource: any, index: number) => <small key={`${resource.resource_id ?? resource.provider ?? "resource"}-${index}`}>{prettyStatus(resource.capability)}: {resource.name ?? resource.provider} · {resource.version ?? "unversioned"}</small>)}{stage.issues.map((issue: any, index: number) => <small className="preflight-stage-issue" key={`${issue.code ?? "issue"}-${index}`}>{prettyStatus(issue.capability)}: {say(issue.message ?? issue.code)}</small>)}</div>)}</details>}
          </div>}
          <SourceUseTable rows={(((analysis?.steps as Step[] | undefined) ?? []).find(step => step.step_id === "build_evidence")?.metadata?.source_use as never[] | undefined) ?? []} />
          {annotationProgress && <div className="run-meta"><span>{t("workspace.annotationCheckpoints")} {annotationProgress.completed}/{annotationProgress.total}</span></div>}
          {analysis?.started_at && <div className="run-meta"><span>{t("workspace.started")} {formatDate(analysis.started_at)}</span><span>{t("workspace.lastUpdate")} {formatDate(analysis.completed_at ?? analysis.started_at)}</span></div>}
          {analysis?.next_step && ["REQUIRES_REVIEW", "BLOCKED", "FAILED", "RESOURCE_FAILURE"].includes(String(analysis?.status)) && (
            <div className="ready-callout">
              <strong>{t("workspace.nextRequiredAction")}</strong>
              <p><strong>{prettyStatus(String(analysis.status))}</strong> · <strong>{prettyStatus(String(analysis.next_step))}</strong></p>
              {nextActionHref(String(analysis.next_step)) && (
                <Link className="secondary link-button" href={nextActionHref(String(analysis.next_step)) as string}>
                  {t("workspace.openNextStep")}
                </Link>
              )}
            </div>
          )}
        </section>
      </section>}

      {show("analysis") && <section id="artifacts" className="panel artifacts-panel">
        <div className="panel-head"><div><div className="section-kicker">{t("workspace.files")}</div><h3>{caseArtifacts.length} {t("workspace.files")}</h3><p className="muted">{t("workspace.filesLead")}</p></div><button type="button" className="secondary" onClick={() => void refreshCaseArtifacts()}>{t("workspace.refreshFiles")}</button></div>
        {!caseArtifacts.length ? <div className="empty small"><strong>{t("workspace.noFiles")}</strong></div> : <>
          <div className="artifacts-list">{caseArtifacts.filter(a => !isWorkingFile(a)).map(fileRow)}</div>
          {caseArtifacts.some(isWorkingFile) && <details className="working-files"><summary>{t("workspace.workingFiles")} ({caseArtifacts.filter(isWorkingFile).length})</summary><div className="artifacts-list">{caseArtifacts.filter(isWorkingFile).map(fileRow)}</div></details>}
        </>}
      </section>}

      {show("variants") && analysis?.workflow_id === "cnv-v1" && <CnvCalls analysisId={analysisId} selectedId={selectedVariantId} onSelect={setSelectedVariantId}
        refreshKey={["SUCCEEDED", "REQUIRES_REVIEW"].includes(analysis?.status ?? "") ? `${analysisId}:${reportRefresh}` : ""} />}
      {show("variants") && analysis?.workflow_id === "pgx-v1" && <PgxResult analysisId={analysisId}
        refreshKey={["SUCCEEDED", "REQUIRES_REVIEW"].includes(analysis?.status ?? "") ? `${analysisId}:${reportRefresh}` : ""} />}
      {show("variants") && analysis?.workflow_id === "chromosomes-v1" && <GeneCopyResult kind="chromosomes" analysisId={analysisId}
        refreshKey={["SUCCEEDED", "REQUIRES_REVIEW"].includes(analysis?.status ?? "") ? `${analysisId}:${reportRefresh}` : ""} />}
      {show("variants") && analysis?.workflow_id === "gene-copies-v1" && <GeneCopyResult analysisId={analysisId}
        refreshKey={["SUCCEEDED", "REQUIRES_REVIEW"].includes(analysis?.status ?? "") ? `${analysisId}:${reportRefresh}` : ""} />}
      {show("variants") && analysis?.workflow_id === "rearrangements-v1" && <RearrangementResults analysisId={analysisId}
        refreshKey={["SUCCEEDED", "REQUIRES_REVIEW"].includes(analysis?.status ?? "") ? `${analysisId}:${reportRefresh}` : ""} />}
      {show("variants") && analysis?.workflow_id === "repeats-v1" && <RepeatResults analysisId={analysisId}
        refreshKey={["SUCCEEDED", "REQUIRES_REVIEW"].includes(analysis?.status ?? "") ? `${analysisId}:${reportRefresh}` : ""} />}
      {show("variants") && analysis?.workflow_id === "mito-v1" && <MitoCalls analysisId={analysisId} selectedId={selectedVariantId} onSelect={setSelectedVariantId}
        refreshKey={["SUCCEEDED", "REQUIRES_REVIEW"].includes(analysis?.status ?? "") ? `${analysisId}:${reportRefresh}` : ""} />}
      {show("variants") && !["cnv-v1", "mito-v1", "gene-copies-v1", "repeats-v1", "rearrangements-v1", "chromosomes-v1", "pgx-v1"].includes(analysis?.workflow_id ?? "") && <VariantTable fetchPage={fetchVariantPage}
        refreshKey={analysisId && ["SUCCEEDED", "REQUIRES_REVIEW"].includes(analysis?.status ?? "") ? `${analysisId}:${reportRefresh}` : ""}
        selectedId={selectedVariantId} onSelect={setSelectedVariantId}
        onDownload={(format) => { if (!analysisId) return; setMessage(t("workspace.fileBeingMade")); void downloadAuthenticated(`/analyses/${analysisId}/complete-variant-report.${format}`, `siraloom-variants-${analysisId}.${format}`).then((saved) => { if (saved) setMessage(""); }); }} />}

      {show("variants") && !["gene-copies-v1", "repeats-v1", "rearrangements-v1", "chromosomes-v1", "pgx-v1"].includes(analysis?.workflow_id ?? "") && <section className="detail-grid">
        <section id="evidence" className="panel evidence-panel">
          <div className="panel-head"><div><div className="section-kicker">{t("workspace.evidenceSection")}</div><h3>{t("workspace.variantEvidence")}</h3></div></div>
          {variantDetail && <div className="literature-search">
            <div>
              <strong>{t("workspace.literatureDiscovery")}</strong>
            </div>
            {annotatedGeneSymbols.length ? <div className="actions-row">
              <label htmlFor="literature-gene">{t("workspace.annotatedGene")}</label>
              <select id="literature-gene" value={literatureGene} onChange={(event) => { literatureSearchKeyRef.current = null; setLiteratureGene(event.target.value); }} disabled={literatureBusy}>
                {annotatedGeneSymbols.map((symbol) => <option key={symbol} value={symbol}>{symbol}</option>)}
              </select>
              <a className="secondary link-button" target="_blank" rel="noreferrer" href={`https://pubmed.ncbi.nlm.nih.gov/?term=${encodeURIComponent(`${literatureGene || annotatedGeneSymbols[0]} AND (variant OR mutation)`)}`}>{t("workspace.findInPubmed")}</a>
              {pubmedReady && <RoleFence quiet><button className="secondary" type="button" onClick={searchLiterature} disabled={literatureBusy || !analysisId || !selectedVariantId}>
                {literatureBusy ? t("workspace.searchingPubmed") : t("workspace.searchPubmed")}
              </button></RoleFence>}
            </div> : <p className="table-note">{t("workspace.noGeneSymbol")}</p>}
            {literatureResult && <div role="status" aria-live="polite">
              {literatureResult.status === "SUCCESS_NO_MATCH"
                ? <p>{literatureResult.gene_symbol} · {t("workspace.literatureNoMatch")}</p>
                : <div><p>{literatureResult.gene_symbol} · {literatureResult.candidates.length} {t("workspace.citationCandidates")}</p>
                  {literatureResult.candidates.map((candidate) => <article className="evidence-item" key={candidate.evidence_id}>
                    <div><strong>{say(candidate.title)}</strong><span>{candidate.citation ?? `PMID ${candidate.pmid}`}</span></div>
                    <a href={candidate.source_url} target="_blank" rel="noreferrer">{t("workspace.openPubmed")}</a>
                  </article>)}
                </div>}
            </div>}
          </div>}
          {!variantDetail ? <div className="empty"><strong>{t("workspace.noVariantSelected")}</strong><p>{t("workspace.selectVariantAfterAnalysis")}</p></div> : <div className="evidence-stack">
            <div className="identity-card"><div><span>{t("workspace.canonical")}</span><strong>{String(variantDetail.variant.canonical_key ?? "—")}</strong></div><div><span>{t("workspace.normalization")}</span><strong>{String(variantDetail.variant.normalization_status ?? "—")}</strong></div></div>
            <div className="evidence-list">
              {variantDetail.population.map((item, index) => <div className="evidence-item" key={`pop-${index}`}><div><strong>{t("workspace.population")} · {say(String(item.label ?? item.population ?? t("workspace.unknown")))}</strong><span>{prettyStatus(item.availability ?? "—")}</span></div><code>{item.af == null ? t("workspace.noData") : Number(item.af) === 0 ? "0" : Number(item.af).toExponential(2)}</code></div>)}
              {variantDetail.evidence.map((item, index) => { const key = `ev-${index}`; const open = expandedEvidence === key; return <div className="evidence-item evidence-click" key={key} onClick={() => setExpandedEvidence(open ? null : key)}><div><strong>{item.type ? prettyStatus(item.type) : t("workspace.evidence")}</strong><span>{say(String(item.source ?? t("workspace.unknownSource")))} · {String(item.source_version ?? t("workspace.unversioned"))}</span></div><span>{open ? "−" : "+"}</span>{open && !!item.statement && <p>{say(String(item.statement))}</p>}{open && <pre className="evidence-json">{JSON.stringify(item.payload ?? item.statement ?? {}, null, 2)}</pre>}</div>; })}
              {variantDetail.evidence.length === 0 && variantDetail.population.length === 0 && <div className="empty small"><strong>{t("workspace.noEvidence")}</strong></div>}
            </div>
          </div>}
        </section>

        <section id="review" className="panel review-panel">
          <div className="panel-head"><div><div className="section-kicker">{t("workspace.reviewSection")}</div><h3>{t("workspace.humanDecisionWorkspace")}</h3></div>{review?.review_status && <span className={`badge ${statusTone(review.review_status)}`}>{prettyStatus(review.review_status)}</span>}</div>
          {!review ? (reviewDenied
            ? <div className="empty"><strong>{t("workspace.reviewNoAccess")}</strong><p>{t("workspace.reviewNoAccessHint")}</p></div>
            : <div className="empty"><strong>{t("workspace.reviewPending")}</strong><p>{t("workspace.automatedOutputProposed")}</p></div>) : <>
            {selectedVariantId && <Link className="button small" href={`/app/review?variant=${selectedVariantId}`}>{t("workspace.openReviewSteps")}</Link>}
            <div className="classification-banner"><span>{t("workspace.proposedCurrent")}</span><strong>{String(review.classification?.result ?? t("workspace.noClassification"))}</strong><small>{t("workspace.reviewRevision")} {String(review.classification?.review_version ?? 0)}</small></div>
            {(!review.classification || Boolean(review.classification.metadata?.criterion_review_requires_reassessment)) && (analysis?.steps as Step[] | undefined)?.some(step => step.step_id === "acmg_assessment" && step.status === "REQUIRES_REVIEW" && ["NO_AUTOMATABLE_CLINGEN_CONTEXT", "ACMG_VARIANTS_REQUIRE_REVIEW", "CLASSIFICATION_COMBINATION_REQUIRES_REVIEW", "SCIENTIFIC_EVIDENCE_GAP_REQUIRES_REVIEW"].includes(String(step.error_code))) && <div className="manual-classification-form">
              <div className="section-kicker">{t("workspace.manualClassificationTitle")}</div>
              {review.classification?.metadata?.criterion_review_requires_reassessment
                ? <p className="quiet">{String(review.classification.metadata.criterion_review_reassessment_reason ?? t("workspace.manualClassificationHelp"))} {t("workspace.manualReassessmentRequired")}</p>
                : <p>{t("workspace.manualClassificationHelp")}</p>}
              <label>{t("workspace.manualClassificationResult")}
                <select value={manualClassificationResult} onChange={event => setManualClassificationResult(event.target.value)}>
                  <option value="PATHOGENIC">{t("workspace.classPathogenic")}</option>
                  <option value="LIKELY_PATHOGENIC">{t("workspace.classLikelyPathogenic")}</option>
                  <option value="VUS">{t("workspace.classVus")}</option>
                  <option value="LIKELY_BENIGN">{t("workspace.classLikelyBenign")}</option>
                  <option value="BENIGN">{t("workspace.classBenign")}</option>
                </select>
              </label>
              <label>{t("workspace.manualClassificationEvidence")}
                <select value={manualClassificationEvidenceId} onChange={event => setManualClassificationEvidenceId(event.target.value)}>
                  <option value="">{t("workspace.selectEvidence")}</option>
                  {manualClassificationEvidence.map(item => <option key={String(item.id)} value={String(item.id)}>{prettyStatus(item.type ?? "EVIDENCE")} — {say(String(item.statement ?? item.source ?? item.id))}</option>)}
                </select>
              </label>
              <label>{t("workspace.manualClassificationRationale")}
                <textarea value={manualClassificationReason} onChange={(event: ChangeEvent<HTMLTextAreaElement>) => setManualClassificationReason(event.target.value)} rows={3} />
              </label>
              <button className="primary" type="button" onClick={() => void proposeManualClassification()} disabled={busy || !manualClassificationEvidence.length}>{t("workspace.manualClassificationSubmit")}</button>
            </div>}
            <div className="actions-row"><button className="secondary" onClick={startReview} disabled={!review.classification || review.review_status === "APPROVED"}>{t("workspace.startReview")}</button></div>
            <details className="own-evidence"><summary>{t("workspace.ownEvidence")}</summary>
              <p className="quiet">{t("workspace.ownEvidenceHelp")}</p>
              <label>{t("workspace.ownEvidenceType")}<select value={ownEvidence.type} onChange={(e) => setOwnEvidence((current) => ({ ...current, type: e.target.value }))}>
                {["LITERATURE", "GENE_DISEASE", "PHENOTYPE"].map((value) => <option key={value} value={value}>{prettyStatus(value)}</option>)}
              </select></label>
              <label>{t("workspace.ownEvidenceSource")}<input value={ownEvidence.source} onChange={(e: ChangeEvent<HTMLInputElement>) => setOwnEvidence((current) => ({ ...current, source: e.target.value }))} /></label>
              <label>{t("workspace.ownEvidenceStatement")}<textarea rows={2} value={ownEvidence.statement} onChange={(e: ChangeEvent<HTMLTextAreaElement>) => setOwnEvidence((current) => ({ ...current, statement: e.target.value }))} /></label>
              <button type="button" className="secondary" onClick={() => void addOwnEvidence()} disabled={!ownEvidence.source.trim() || !ownEvidence.statement.trim()}>{t("workspace.ownEvidenceSave")}</button>
            </details>
            <details className="own-evidence"><summary>{t("workspace.allCriteria")}</summary><div className="criteria-grid">{[...review.criteria].sort((a, b) => criterionRank(a.state) - criterionRank(b.state)).map((item) => {
              const automatedStrength = String(item.automated_assessment?.strength ?? "");
              const strengths = item.criterion === "BA1" ? ["STANDALONE"] : ["SUPPORTING", "MODERATE", "STRONG", "VERY_STRONG"];
              const linked = linkedEvidence(item);
              return <div className="criterion-card" key={item.criterion} data-state={item.state}>
                <div className="criterion-head"><strong>{item.criterion}</strong><span className={`badge ${statusTone(item.state)}`}>{prettyStatus(item.state)}</span></div>
                <p>{say(item.automated_assessment?.reason ?? t("workspace.noAutomatedRationale"))}</p>
                <label>{t("review.selectStrength")}<select value={criterionStrengths[item.criterion] ?? automatedStrength} onChange={(e) => setCriterionStrengths((current) => ({ ...current, [item.criterion]: e.target.value }))}>
                  <option value="">{t("review.selectStrength")}</option>
                  {strengths.map((value) => <option key={value} value={value}>{prettyStatus(value)}</option>)}
                </select></label>
                {!linked.length && <label>{t("workspace.selectEvidence")}<select value={criterionEvidence[item.criterion] ?? ""} onChange={(e) => setCriterionEvidence((current) => ({ ...current, [item.criterion]: e.target.value }))}>
                  <option value="">{t("workspace.selectEvidence")}</option>
                  {manualClassificationEvidence.map((row) => <option key={String(row.id)} value={String(row.id)}>{prettyStatus(row.type ?? "EVIDENCE")} — {say(String(row.statement ?? row.source ?? row.id))}</option>)}
                </select></label>}
                <label>{t("workspace.criterionReviewReason")}<input value={criterionReasons[item.criterion] ?? ""} onChange={(e: ChangeEvent<HTMLInputElement>) => setCriterionReasons((current) => ({ ...current, [item.criterion]: e.target.value }))} placeholder={t("workspace.criterionReasonPlaceholder")} /></label>
                <div className="mini-actions"><button type="button" onClick={() => reviewCriterion(item.criterion, "ACCEPT")} className="ghost">{t("workspace.accept")}</button><button type="button" onClick={() => reviewCriterion(item.criterion, "REJECT")} className="ghost danger-text">{t("workspace.reject")}</button></div>
              </div>;
            })}</div></details>
            <label>{t("workspace.finalApprovalReason")}<textarea value={reviewReason} onChange={(e: ChangeEvent<HTMLTextAreaElement>) => setReviewReason(e.target.value)} placeholder={t("workspace.approvalReasonPlaceholder")} rows={3} /></label>
            <label>{t("workspace.interpretationSummary")}<textarea value={interpretationText} onChange={(e: ChangeEvent<HTMLTextAreaElement>) => setInterpretationText(e.target.value)} placeholder={t("workspace.interpretationPlaceholder")} rows={4} maxLength={10000} /></label>
            <div className="actions-row"><button className="primary" onClick={approve} disabled={review.review_status !== "IN_REVIEW"}>{t("workspace.approveClassification")}</button><button className="secondary" onClick={requestMoreEvidence} disabled={review.review_status !== "IN_REVIEW"}>{t("workspace.requestMoreEvidence")}</button><button className="secondary" onClick={generateReport} disabled={!analysisId || review.review_status !== "APPROVED"}>{t("workspace.generateReport")}</button></div>
            <div className="history"><div className="section-kicker">{t("workspace.decisionHistory")}</div>{review.history.length === 0 ? <p>{t("workspace.noReviewActions")}</p> : review.history.map((item, index) => <div className="history-row" key={`${item.action_type}-${index}`}><span>{formatDate(item.created_at)}</span><strong>{prettyStatus(item.action_type)}</strong><p>{say(item.reason)}</p></div>)}</div>
          </>}
        </section>
      </section>}

      {show("report") && <section className="bottom-grid">
        <section id="report" className="panel report-panel"><div className="panel-head"><div><div className="section-kicker">{t("workspace.reportSection")}</div><h3>{t("workspace.finalReport")}</h3></div>{report?.status && <span className={`badge ${statusTone(report.status)}`}>{prettyStatus(report.status)}</span>}</div>{!report ? <div className="empty"><strong>{t("workspace.noReportGenerated")}</strong><p>{t("workspace.reportPending")}</p><Link className="primary link-button" href="/app/reports">{t("workspace.openReportability")}</Link></div> : <div className="report-preview"><div className="report-title">{t("workspace.reportTitle")} v{String(report.version)}</div><div className="report-summary">{(report.content?.findings ?? []).length ? (report.content.findings as any[]).map((f, i) => <p key={i}><strong>{f.gene} {f.hgvs?.c_mane_refseq ?? f.hgvs?.c} {f.hgvs?.p ?? ""}</strong> · {prettyStatus(f.classification)}{f.conditions?.[0]?.disease ? ` · ${f.conditions[0].disease}` : ""}</p>) : String(report.content?.summary?.overall_result ?? t("workspace.noReportedFinding"))}</div>{report.status !== "FINAL" && <p className="quiet">{t("workspace.signElsewhere")}</p>}<div className="actions-row">{report.status !== "FINAL" && <Link className="primary link-button" href="/app/reports">{t("workspace.openReportability")}</Link>}{(report.signed_artifact_id || report.artifact_id) && <button className="secondary" onClick={() => downloadAuthenticated(`/artifacts/${report.signed_artifact_id || report.artifact_id}/download`, reportFileName(caseIdentifier, report.version))}>{t("workspace.downloadPdf")}</button>}{report.status === "FINAL" && reportId && <button className="secondary" onClick={() => downloadAuthenticated(`/reports/${reportId}/fhir`, `siraloom-report-${reportId}.fhir.json`)}>{t("workspace.downloadFhir")}</button>}</div></div>}</section>
        <section id="audit" className="panel audit-panel"><div className="panel-head"><div><div className="section-kicker">{t("workspace.auditSection")}</div><h3>{t("workspace.caseTimeline")}</h3></div><span className="badge neutral">{auditEvents.length} {t("workspace.eventsCount")}</span></div><div className="audit-callout"><strong>{t("workspace.auditReconstructable")}</strong><p>{t("workspace.auditLead")}</p></div><div className="audit-timeline">{auditEvents.length === 0 ? <div className="empty small"><strong>{t("workspace.noAuditEvents")}</strong></div> : auditEvents.slice().reverse().slice(0, 20).map((event) => { const expanded = expandedAuditId === event.event_id; return <div className={`audit-event ${expanded ? "expanded" : ""}`} key={event.event_id} onClick={() => setExpandedAuditId(expanded ? null : event.event_id)}><span>{formatDate(event.occurred_at)}</span><div><strong>{prettyStatus(event.event_type)}</strong><small>{event.actor_name ?? (event.actor_type === "HUMAN" ? event.actor_id ?? "—" : t("audit.automatic"))}</small>{event.reason && <p>{say(event.reason)}</p>}{expanded && <pre className="audit-json">{JSON.stringify({ before_state: event.before_state, after_state: event.after_state, input_artifacts: event.input_artifacts, output_artifacts: event.output_artifacts, software: event.software, workflow: event.workflow, resource_versions: event.resource_versions, subject: { type: event.subject_type, id: event.subject_id } }, null, 2)}</pre>}</div><span className="audit-toggle">{expanded ? "−" : "+"}</span></div>; })}</div><button className="secondary full" onClick={exportHistory} disabled={!caseId}>{t("workspace.exportHistory")}</button>{exportId && <><div className="keyline"><span>{t("workspace.export")}</span><code>{exportId}</code></div><div className="keyline"><span>{t("workspace.status")}</span><strong>{exportStatus ? prettyStatus(exportStatus) : t("workspace.queued")}</strong></div>{exportStatus === "SUCCEEDED" && <button className="secondary full" onClick={() => downloadAuthenticated(`/exports/${exportId}/download`, `siraloom-case-history-${exportId}.zip`)}>{t("workspace.downloadHistoryZip")}</button>}</>}</section>
      </section>}

      <footer className="footer"><span>SIRALOOM</span><span>{t("workspace.footer")}</span></footer>
    </div>
  );
}
