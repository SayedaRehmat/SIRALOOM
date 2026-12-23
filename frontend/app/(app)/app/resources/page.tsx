"use client";

import { RESOURCE_WORK_ROLES, myRole } from "../../../../lib/my-role";
import { refusalText } from "../../../../lib/server-text";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { getAccessToken } from "../../../../lib/auth-client";
import { API_BASE } from "../../../../lib/api-base";
import { useLanguage } from "../../../../lib/i18n";
import { DataSources } from "../../../../components/data-sources";
import { uiLocale } from "../../../../lib/locale";

const RESOURCE_TYPES = [
  "REFERENCE_PACKAGE", "ANNOTATION_ENGINE", "ANNOTATION_CACHE", "POPULATION", "EVIDENCE",
  "POPULATION_SECONDARY", "CLINICAL_DATABASE", "PHENOTYPE_ONTOLOGY",
  "COMPUTATIONAL_PREDICTOR", "SPLICING_PREDICTOR", "FUNCTIONAL_EVIDENCE",
  "LITERATURE_PROVIDER", "ACMG_RULE_SPECIFICATION", "GENE_DISEASE",
  "INTERNAL_LAB_EVIDENCE", "DISEASE_ONTOLOGY", "GENE_PANEL", "DOSAGE_SENSITIVITY",
];
const PROFILE_ROWS = [
  { id: "WES_GRCh38_STANDARD", scope: "WES", build: "GRCh38", required: "REFERENCE_PACKAGE · ANNOTATION_ENGINE · POPULATION · ACMG_RULE_SPECIFICATION" },
  { id: "WGS_GRCh38_STANDARD", scope: "WGS", build: "GRCh38", required: "REFERENCE_PACKAGE · ANNOTATION_ENGINE · POPULATION · ACMG_RULE_SPECIFICATION" },
  { id: "WES_GRCh37_STANDARD", scope: "WES", build: "GRCh37", required: "REFERENCE_PACKAGE · ANNOTATION_ENGINE · POPULATION · ACMG_RULE_SPECIFICATION" },
];

type Resource = {
  passed_checks?: string[];
  resource_id: string;
  name: string;
  provider: string;
  resource_type: string;
  version: string;
  genome_build?: string | null;
  access_method: string;
  checksum?: string | null;
  location?: string | null;
  status: string;
  organization_id?: string | null;
  metadata?: Record<string, unknown> | null;
  created_at?: string;
};
type Approval = {
  approval_id: string;
  resource_id: string;
  organization_id: string;
  qualification_id: string;
  status: string;
  version: number;
  requested_at?: string;
};
type StagingRecord = { staging_id: string; status: string; attempt?: number; expected_sha256?: string | null; observed_sha256?: string | null; expected_size_bytes?: number | null; observed_size_bytes?: number | null; error_code?: string | null; error_message?: string | null; storage_preflight?: Record<string, any>; dispatch?: Record<string, any>; metadata?: Record<string, any>; };
type ProviderFailure = { event_id: string; provider_id: string | null; error_type: string | null; occurred_at: string; event_hash: string | null };

async function apiFetch(path: string, init: RequestInit = {}) {
  const token = await getAccessToken();
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init.headers ?? {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.body && !((init.headers as Record<string, string> | undefined)?.["Content-Type"]) ? { "Content-Type": "application/json" } : {}),
    },
  });
  const text = await response.text();
  let body: any = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = text; }
  if (!response.ok) throw new Error(refusalText(body, response.status));
  return body;
}

function formatBytes(value?: number | null) {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return "—";
  if (value < 1024) return `${value} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let amount = value / 1024;
  let index = 0;
  while (amount >= 1024 && index < units.length - 1) { amount /= 1024; index += 1; }
  return `${amount.toFixed(amount >= 100 ? 0 : amount >= 10 ? 1 : 2)} ${units[index]}`;
}

function statusClass(status: string) {
  if (["ACTIVE", "APPROVED", "QUALIFIED"].includes(status)) return "success";
  if (["REJECTED", "INTEGRITY_FAILED", "INVALID", "PREFLIGHT_FAILED"].includes(status)) return "danger";
  if (["CANDIDATE", "PENDING", "DISCOVERED", "READY_TO_STAGE", "STAGING"].includes(status)) return "active";
  return "neutral";
}

const METADATA_TEMPLATE = JSON.stringify({
  source_contract: {
    publisher: "REPLACE_WITH_AUTHORITATIVE_PUBLISHER",
    canonical_source_url: "https://publisher.example.org/resource",
    artifact_url: "https://publisher.example.org/exact-release-file",
    release_identity: "REPLACE_WITH_EXACT_RELEASE",
    access_mode: "PUBLIC",
    license_status: "REVIEW_REQUIRED",
    license_url: null,
    terms_url: null,
    checksum_status: "UNKNOWN",
    authority_evidence_url: "https://publisher.example.org/resource-documentation"
  },
  execution: {
    provider_id: "REPLACE_WITH_PROVIDER_ID",
    provider_version: "REPLACE_WITH_EXACT_VERSION",
    access_method: "LOCAL",
    endpoint: null,
    location: "/absolute/path/on/lab-runtime",
    dataset: "REPLACE_WITH_DATASET_OR_CACHE",
    execution_scope: "SNV_INDEL",
    toolchain: {}
  },
  capabilities: []
}, null, 2);

// The same lists as the API (backend/app/api/v1/resources.py): a button nobody in this role may use is greyed out
// and says who may, instead of failing after the click.
const RESOURCE_ACTION_ROLES = {
  qualify: ["platform_admin", "lab_director", "bioinformatician"],
  requestApproval: ["platform_admin", "organization_admin", "lab_director", "bioinformatician"],
  decide: ["platform_admin", "organization_admin", "lab_director"],
  activate: ["platform_admin", "lab_director"],
};

export default function ResourcesPage() {
  const { label: pretty, say } = useLanguage();
  const { t } = useLanguage();
  const [resources, setResources] = useState<Resource[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [typeFilter, setTypeFilter] = useState("ALL");
  const [showRegister, setShowRegister] = useState(false);
  const [pendingQualification, setPendingQualification] = useState<Record<string, boolean>>({});
  const [qualificationVersion, setQualificationVersion] = useState("siraloom-resource-qualification-v1");
  const [decisionReason, setDecisionReason] = useState("");
  const [metadataText, setMetadataText] = useState(METADATA_TEMPLATE);
  const [qualificationResults, setQualificationResults] = useState<Record<string, any>>({});
  const [stagingConfig, setStagingConfig] = useState<Record<string, any> | null>(null);
  const [capacitySnapshot, setCapacitySnapshot] = useState<Record<string, any> | null>(null);
  const [stagingRows, setStagingRows] = useState<Record<string, StagingRecord[]>>({});
  const [sessionRole, setSessionRole] = useState<string | null>(null);
  const [providerFailures, setProviderFailures] = useState<ProviderFailure[]>([]);
  const [providerFailuresLoading, setProviderFailuresLoading] = useState(false);
  const [stageOpenResourceId, setStageOpenResourceId] = useState<string | null>(null);
  const [stagingForm, setStagingForm] = useState({ source_uri: "", expected_size_bytes: "", expected_sha256: "" });
  const [form, setForm] = useState({
    name: "", provider: "", resource_type: "REFERENCE_PACKAGE", version: "",
    genome_build: "GRCh38", access_method: "LOCAL", location: "", checksum: "",
    license_text: "", population_definition: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const mayWork = RESOURCE_WORK_ROLES.includes(await myRole());
      const [resourceRows, approvalRows, stagingConfiguration, capacity] = await Promise.all([
        apiFetch("/resources?status="),
        mayWork ? apiFetch("/resources/approvals/pending").catch(() => []) : [],
        mayWork ? apiFetch("/resources/staging/config").catch(() => null) : null,
        mayWork ? apiFetch("/storage/capacity").catch(() => null) : null,
      ]);
      setResources(Array.isArray(resourceRows) ? resourceRows : []);
      setApprovals(Array.isArray(approvalRows) ? approvalRows : []);
      setStagingConfig(stagingConfiguration && typeof stagingConfiguration === "object" ? stagingConfiguration : null);
      setCapacitySnapshot(capacity && typeof capacity === "object" ? capacity : null);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("resources.loadError"));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => { void load(); }, [load]);

  const loadProviderFailures = useCallback(async () => {
    setProviderFailuresLoading(true);
    try {
      const rows = await apiFetch("/resources/provider-failures?limit=50");
      setProviderFailures(Array.isArray(rows) ? rows : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("resources.providerFailuresLoadError"));
    } finally {
      setProviderFailuresLoading(false);
    }
  }, [t]);

  useEffect(() => {
    let active = true;
    apiFetch("/auth/session").then(session => {
      if (!active) return;
      const role = typeof session?.role === "string" ? session.role : null;
      setSessionRole(role);
      if (role === "platform_admin") void loadProviderFailures();
    }).catch(() => {
      if (active) setSessionRole(null);
    });
    return () => { active = false; };
  }, [loadProviderFailures]);

  const loadStaging = useCallback(async (resourceId: string) => {
    try {
      const rows = await apiFetch(`/resources/${resourceId}/staging`);
      setStagingRows(current => ({ ...current, [resourceId]: Array.isArray(rows) ? rows : [] }));
    } catch (e) {
      setError(e instanceof Error ? e.message : t("resources.operationFailed"));
    }
  }, [t]);

  async function openStaging(resource: Resource) {
    setStageOpenResourceId(resource.resource_id);
    const sourceContract = (resource.metadata?.source_contract ?? {}) as Record<string, unknown>;
    setStagingForm({
      source_uri: String(sourceContract.artifact_url ?? ""),
      expected_size_bytes: "",
      expected_sha256: String(resource.checksum ?? ""),
    });
    await loadStaging(resource.resource_id);
  }

  async function prepareStaging(resource: Resource) {
    setBusy(`stage-${resource.resource_id}`); setError(""); setMessage("");
    try {
      const expectedSize = Number(stagingForm.expected_size_bytes);
      if (!Number.isSafeInteger(expectedSize) || expectedSize <= 0) throw new Error(t("resources.sizeRequired"));
      if (!/^[a-fA-F0-9]{64}$/.test(stagingForm.expected_sha256.trim())) throw new Error(t("resources.checksumRequired"));
      const result = await apiFetch(`/resources/${resource.resource_id}/staging`, {
        method: "POST",
        body: JSON.stringify({
          source_uri: stagingForm.source_uri.trim() || null,
          expected_sha256: stagingForm.expected_sha256.trim(),
          expected_size_bytes: expectedSize,
          storage_backend: "ORGANIZATION_LOCAL_FILESYSTEM",
        }),
      });
      setMessage(result.status === "READY_TO_STAGE" ? t("resources.stagingReady") : t("resources.stagingBlocked"));
      await loadStaging(resource.resource_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("resources.operationFailed"));
      await loadStaging(resource.resource_id);
    } finally { setBusy(null); }
  }

  async function executeStaging(resource: Resource, record: StagingRecord) {
    setBusy(`stage-${resource.resource_id}`); setError(""); setMessage("");
    try {
      const result = await apiFetch(`/resources/${resource.resource_id}/staging/${record.staging_id}/execute`, { method: "POST" });
      setMessage(["PUBLISHED","QUEUING","RUNNING"].includes(String(result.dispatch?.status ?? "").toUpperCase()) ? t("resources.stagingQueued") : result.status === "STAGED" ? t("resources.stagingCompleted") : t("resources.stagingBlocked"));
      await loadStaging(resource.resource_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("resources.operationFailed"));
      await loadStaging(resource.resource_id);
    } finally { setBusy(null); }
  }

  useEffect(() => {
    if (!stageOpenResourceId) return;
    const rows = stagingRows[stageOpenResourceId] ?? [];
    const active = rows.some(row => row.status === "STAGING" || ["QUEUING","PUBLISHED","RUNNING"].includes(String(row.dispatch?.status ?? "").toUpperCase()));
    if (!active) return;
    const timer = window.setInterval(() => { void loadStaging(stageOpenResourceId); }, 3000);
    return () => window.clearInterval(timer);
  }, [stageOpenResourceId, stagingRows, loadStaging]);

  const LOCAL_STAGING_METHODS = new Set(["LOCAL", "FILE", "LOCAL_ONLY"]);
  const localStagingEnabled = (stagingConfig?.local_source_roots ?? []).length > 0;
  const stagingEnabledFor = (resource: Resource) => resource.access_method === "HTTPS" ? Boolean(stagingConfig?.remote_staging_enabled) : localStagingEnabled;
  useEffect(() => {
    const ids = Object.keys(pendingQualification);
    if (!ids.length) return;
    const timer = window.setInterval(() => {
      for (const id of ids) {
        const resource = resources.find(r => r.resource_id === id);
        if (resource) void runQualification(resource);
      }
    }, 15000);
    return () => window.clearInterval(timer);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingQualification, resources]);

  const resourcesById = useMemo(() => new Map(resources.map(r => [r.resource_id, r])), [resources]);
  const visibleResources = useMemo(() => resources.filter(r =>
    (statusFilter === "ALL" || r.status === statusFilter) &&
    (typeFilter === "ALL" || r.resource_type === typeFilter)
  ), [resources, statusFilter, typeFilter]);

  async function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(""); setError("");
    let metadata: Record<string, unknown>;
    try {
      metadata = JSON.parse(metadataText);
      if (!metadata || Array.isArray(metadata) || typeof metadata !== "object") throw new Error(t("resources.metadataObject"));
      const source = metadata.source_contract && typeof metadata.source_contract === "object" ? metadata.source_contract as Record<string, unknown> : null;
      const execution = metadata.execution && typeof metadata.execution === "object" ? metadata.execution as Record<string, unknown> : null;
      // Keep duplicated immutable identity fields aligned with the registry form.
      if (source) source.release_identity = form.version.trim();
      if (execution) {
        execution.provider_id = form.provider.trim();
        // provider_version names the runtime adapter (for example "vcf-tabix" for local gnomAD,
        // "release-xml-v1" for ClinVar), which is not the dataset release. Default it to the
        // release only when the metadata does not state it.
        const declaredAdapterVersion = String(execution.provider_version ?? "").trim();
        if (!declaredAdapterVersion || declaredAdapterVersion === "REPLACE_WITH_EXACT_VERSION") execution.provider_version = form.version.trim();
        execution.access_method = form.access_method;
        execution.location = form.location.trim();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : t("resources.metadataInvalid"));
      return;
    }
    setBusy("register");
    try {
      await apiFetch("/resources", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          genome_build: form.genome_build || null,
          checksum: form.checksum.trim() || null,
          license_text: form.license_text.trim() || null,
          population_definition: form.population_definition.trim() || null,
          metadata,
          status: "CANDIDATE",
        }),
      });
      setMessage(t("resources.registered"));
      setShowRegister(false);
      setForm({ name: "", provider: "", resource_type: "REFERENCE_PACKAGE", version: "", genome_build: "GRCh38", access_method: "LOCAL", location: "", checksum: "", license_text: "", population_definition: "" });
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("resources.operationFailed"));
    } finally { setBusy(null); }
  }

  async function runQualification(resource: Resource) {
    setBusy(resource.resource_id); setError(""); setMessage("");
    try {
      const result = await apiFetch(`/resources/${resource.resource_id}/qualify`, {
        method: "POST",
        body: JSON.stringify({ qualification_version: qualificationVersion.trim() }),
      });
      setQualificationResults(current => ({ ...current, [resource.resource_id]: result }));
      const running = result.passed == null && ["QUEUED", "IN_PROGRESS"].includes(String(result.outcome ?? ""));
      setMessage(running ? t("resources.qualificationRunning") : result.passed ? t("resources.qualificationResult") : t("resources.qualificationBlocked"));
      if (running) setPendingQualification(current => ({ ...current, [resource.resource_id]: true }));
      else setPendingQualification(current => { const next = { ...current }; delete next[resource.resource_id]; return next; });
      await load();
    } catch (e) {
      await load();   // clears the error line, so the reason is shown after it
      setError(e instanceof Error ? e.message : t("resources.operationFailed"));
    } finally { setBusy(null); }
  }

  async function requestApproval(resource: Resource) {
    setBusy(resource.resource_id); setError(""); setMessage("");
    try {
      await apiFetch(`/resources/${resource.resource_id}/approval-request`, {
        method: "POST",
        body: JSON.stringify({ qualification_version: qualificationVersion.trim() }),
      });
      setMessage(t("resources.approvalRequested"));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("resources.operationFailed"));
    } finally { setBusy(null); }
  }

  async function decideApproval(approval: Approval, decision: "APPROVED" | "REJECTED" | "DEFERRED") {
    if (!decisionReason.trim()) { setError(t("resources.reasonRequired")); return; }
    setBusy(approval.approval_id); setError(""); setMessage("");
    try {
      await apiFetch(`/resources/approvals/${approval.approval_id}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision, expected_version: approval.version, reason: decisionReason.trim() }),
      });
      setDecisionReason("");
      setMessage(t("resources.approvalDecided"));
      await load();
    } catch (e) {
      await load();   // clears the error line, so the reason is shown after it
      setError(e instanceof Error ? e.message : t("resources.operationFailed"));
    } finally { setBusy(null); }
  }

  async function activate(resource: Resource, supersedeConflicting = false) {
    setBusy(resource.resource_id); setError(""); setMessage("");
    try {
      await apiFetch(`/resources/${resource.resource_id}/activate`, {
        method: "POST",
        body: JSON.stringify({ qualification_version: qualificationVersion.trim(), supersede_conflicting: supersedeConflicting }),
      });
      setMessage(t("resources.activated"));
      await load();
    } catch (e) {
      const text = e instanceof Error ? e.message : "";
      // Another active resource of the same kind and provider: the director chooses which one analyses use.
      if (!supersedeConflicting && text.includes("could not choose") && window.confirm(`${text}\n\n${t("resources.supersedeConfirm")}`)) {
        setBusy(null);
        await activate(resource, true);
        return;
      }
      setError(text || t("resources.operationFailed"));
    } finally { setBusy(null); }
  }

  async function retire(resource: Resource) {
    const reason = window.prompt(t("resources.retireReasonPrompt"));
    if (!reason || reason.trim().length < 10) return;
    setBusy(resource.resource_id); setError(""); setMessage("");
    try {
      await apiFetch(`/resources/${resource.resource_id}/retire`, {
        method: "POST",
        body: JSON.stringify({ reason: reason.trim() }),
      });
      setMessage(t("resources.retired"));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : t("resources.operationFailed"));
    } finally { setBusy(null); }
  }

  const may = (action: keyof typeof RESOURCE_ACTION_ROLES) => !!sessionRole && RESOURCE_ACTION_ROLES[action].includes(sessionRole);
  const why = (action: keyof typeof RESOURCE_ACTION_ROLES) => may(action) ? undefined
    : `${t("common.allowedRoles")}: ${RESOURCE_ACTION_ROLES[action].filter(role => role !== "platform_admin").map(role => pretty(role)).join(", ")}`;

  return (
    <div className="resources-page">
      <header className="page-heading resources-heading">
        <div>
          <p className="eyebrow">{t("resources.eyebrow")}</p>
          <h1>{t("resources.title")}</h1>
          <p className="lead">{t("resources.lead")}</p>
        </div>
      </header>

      {message && <div className="notice resources-status-message" role="status">{message}</div>}
      {error && <div className="notice error-notice" role="alert">{error}</div>}

      <DataSources onChanged={() => void load()} />

      <details className="panel resources-advanced"><summary><strong>{t("resources.advanced")}</strong> <span className="muted">{t("resources.advancedHelp")}</span></summary>
      <section className="panel resources-governance-note">
        <button type="button" className="secondary" onClick={() => void load()} disabled={loading}>{loading ? t("cases.refreshing") : t("resources.refresh")}</button>{" "}
        <button type="button" className="secondary" onClick={() => setShowRegister(value => !value)}>{showRegister ? t("cases.back") : t("resources.register")}</button>
        <strong>{t("resources.lifecycleNote")}</strong>
        <p>{t("resources.stagingGap")}</p>
        <label className="resources-qualification-version">{t("resources.qualificationVersion")}<input value={qualificationVersion} onChange={e => setQualificationVersion(e.target.value)} /></label>
      </section>

      {sessionRole === "platform_admin" && <section className="panel resources-provider-failures">
        <div className="panel-head">
          <div><p className="eyebrow">{t("resources.providerFailures")}</p><h2>{providerFailures.length} {t("resources.providerFailureRecords")}</h2></div>
          <button type="button" className="secondary" onClick={() => void loadProviderFailures()} disabled={providerFailuresLoading}>{providerFailuresLoading ? t("cases.refreshing") : t("resources.refresh")}</button>
        </div>
        <p className="muted">{t("resources.providerFailuresHelp")}</p>
        {providerFailuresLoading ? <p className="muted" role="status">{t("resources.loadingProviderFailures")}</p> : providerFailures.length === 0 ? <p className="muted">{t("resources.noProviderFailures")}</p> : <div className="resources-table-wrap"><table className="resources-table"><thead><tr><th>{t("resources.provider")}</th><th>{t("resources.failureType")}</th><th>{t("resources.failureTime")}</th></tr></thead><tbody>{providerFailures.map(failure => <tr key={failure.event_id}><td><strong>{failure.provider_id ?? "—"}</strong></td><td><span className="badge danger">{failure.error_type ?? "—"}</span></td><td>{new Date(failure.occurred_at).toLocaleString(uiLocale())}</td></tr>)}</tbody></table></div>}
      </section>}

      {capacitySnapshot && <section className="panel resources-capacity-panel">
        <div className="panel-head"><div><p className="eyebrow">{t("resources.storageCapacity")}</p><h2>{capacitySnapshot.capacity_preflight_enabled ? t("resources.capacityPreflightEnabled") : t("resources.capacityPreflightDisabled")}</h2></div><span className={`badge ${capacitySnapshot.status === "READY" ? "success" : "danger"}`}>{pretty(capacitySnapshot.status)}</span></div>
        <p className="muted">{t("resources.uploadLimit")}: {formatBytes(capacitySnapshot.max_artifact_upload_bytes)} · {t("resources.stagingMax")}: {formatBytes(capacitySnapshot.resource_staging_max_bytes)}</p>
        <div className="resources-capacity-grid">{(capacitySnapshot.roots ?? []).map((root: any) => <div className="resources-capacity-cell" key={root.label}><strong>{pretty(root.label)}</strong><span>{t("resources.freeStorage")}: {formatBytes(root.free_bytes)}</span><span>{t("resources.totalStorage")}: {formatBytes(root.total_bytes)}</span><small>{root.writable ? t("resources.storageWritable") : root.error_code ?? t("resources.capacityPreflightDisabled")}</small></div>)}</div>
        {(capacitySnapshot.issues ?? []).map((issue: any, index: number) => <p className="notice error-notice" key={`${issue.code ?? "capacity"}-${index}`}>{issue.storage ? `${issue.storage}: ` : ""}{issue.code}: {say(issue.message)}</p>)}
        {capacitySnapshot.reservation_supported === false && <p className="muted">{t("workspace.capacityReservationNotProvided")}</p>}
      </section>}

      {showRegister && <section className="panel resources-register-panel">
        <div className="panel-head">
          <div><p className="eyebrow">{t("resources.candidateOnly")}</p><h2>{t("resources.register")}</h2></div>
        </div>
        <p className="muted">{t("resources.registerHelp")}</p>
        <form onSubmit={register} className="resources-form">
          <div className="resources-form-grid">
            <label>{t("resources.name")}<input required value={form.name} onChange={e => setForm(s => ({ ...s, name: e.target.value }))} /></label>
            <label>{t("resources.provider")}<input required value={form.provider} onChange={e => setForm(s => ({ ...s, provider: e.target.value }))} /></label>
            <label>{t("resources.type")}<select required value={form.resource_type} onChange={e => setForm(s => ({ ...s, resource_type: e.target.value }))}>{RESOURCE_TYPES.map(type => <option key={type} value={type}>{pretty(type)}</option>)}</select></label>
            <label>{t("resources.version")}<input required value={form.version} onChange={e => setForm(s => ({ ...s, version: e.target.value }))} /></label>
            <label>{t("resources.build")}<select value={form.genome_build} onChange={e => setForm(s => ({ ...s, genome_build: e.target.value }))}><option value="GRCh38">GRCh38</option><option value="GRCh37">GRCh37</option><option value="">{t("resources.notBuildSpecific")}</option></select></label>
            <label>{t("resources.accessMethod")}<select value={form.access_method} onChange={e => setForm(s => ({ ...s, access_method: e.target.value }))}>{["LOCAL","FILE","LOCAL_ONLY","HTTPS","HTTP_API","REST","GRAPHQL","TABIX","VCF","SQL","S3","GCS","AUTHENTICATED"].map(v => <option key={v} value={v}>{v}</option>)}</select></label>
            <label className="resources-field-wide">{t("resources.location")}<input required={form.access_method !== "HTTPS"} value={form.location} onChange={e => setForm(s => ({ ...s, location: e.target.value }))} placeholder={form.access_method === "HTTPS" ? t("resources.locationCachePlaceholder") : "/data/references/reference.fa"} /></label>
            <label>{t("resources.checksum")}<input value={form.checksum} onChange={e => setForm(s => ({ ...s, checksum: e.target.value }))} placeholder="64 hexadecimal characters" /></label>
            <label>{t("resources.license")}<input value={form.license_text} onChange={e => setForm(s => ({ ...s, license_text: e.target.value }))} /></label>
            <label className="resources-field-wide">{t("resources.populationDefinition")}<input value={form.population_definition} onChange={e => setForm(s => ({ ...s, population_definition: e.target.value }))} /></label>
          </div>
          <label className="resources-metadata-label">{t("resources.sourceExecutionMetadata")}<span className="muted">{t("resources.sourceExecutionHelp")}</span><textarea rows={16} spellCheck={false} value={metadataText} onChange={e => setMetadataText(e.target.value)} /></label>
          <div className="actions-row"><button className="primary" type="submit" disabled={busy === "register"}>{busy === "register" ? t("cases.registering") : t("resources.registerCandidate")}</button><button className="secondary" type="button" onClick={() => setMetadataText(METADATA_TEMPLATE)}>{t("resources.resetTemplate")}</button></div>
        </form>
      </section>}

      <section className="panel resources-catalog-panel">
        <div className="panel-head resources-catalog-header">
          <div><p className="eyebrow">{t("resources.catalog")}</p><h2>{visibleResources.length} / {resources.length} {t("resources.resourcesCount")}</h2></div>
          <div className="resources-filters">
            <label>{t("resources.status")}<select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}><option value="ALL">{t("resources.allStatuses")}</option>{["CANDIDATE","DISCOVERED","READY_TO_STAGE","STAGING","STAGED","QUALIFIED","ACTIVE","REJECTED","INTEGRITY_FAILED","PREFLIGHT_FAILED","INVALID","REMOVED"].map(s => <option key={s} value={s}>{pretty(s)}</option>)}</select></label>
            <label>{t("resources.type")}<select value={typeFilter} onChange={e => setTypeFilter(e.target.value)}><option value="ALL">{t("resources.allTypes")}</option>{RESOURCE_TYPES.map(s => <option key={s} value={s}>{pretty(s)}</option>)}</select></label>
          </div>
        </div>
        {loading ? <p className="muted">{t("cases.refreshing")}</p> : !visibleResources.length ? <div className="empty"><strong>{t("resources.noResources")}</strong></div> :
          <div className="resources-table-wrap"><table className="resources-table"><thead><tr><th>{t("resources.name")}</th><th>{t("resources.type")}</th><th>{t("resources.version")}</th><th>{t("resources.build")}</th><th>{t("resources.status")}</th><th>{t("resources.actions")}</th></tr></thead>
            <tbody>{visibleResources.map(resource => {
              const result = qualificationResults[resource.resource_id];
              const isBusy = busy === resource.resource_id;
              const sourceContract = (resource.metadata?.source_contract ?? {}) as Record<string, unknown>;
              const isGlobalDiscovery = !resource.organization_id && Boolean(resource.metadata?.discovery_provider);
              const sourceChecksumReady = String(sourceContract.checksum_status ?? "").toUpperCase() === "PUBLISHED_AND_VERIFIED";
              const sourceLicenseReady = ["VERIFIED", "NOT_REQUIRED"].includes(String(sourceContract.license_status ?? "").toUpperCase());
              const stageable = ["CANDIDATE", "QUALIFIED"].includes(resource.status) && Boolean(resource.checksum);
              // HTTPS releases are downloaded from an allowed publisher host; locally accessed releases are copied
              // from a lab-mounted source root (RESOURCE_STAGING_LOCAL_SOURCE_ROOTS) into the organization cache.
              // Reference packages are staged through their package flow (FASTA + manifest), not this generic form.
              const canStageRelease = stageable && (resource.access_method === "HTTPS"
                ? sourceChecksumReady && sourceLicenseReady
                : LOCAL_STAGING_METHODS.has(String(resource.access_method).toUpperCase()) && resource.resource_type !== "REFERENCE_PACKAGE" && localStagingEnabled);
              const checked = Boolean(result?.passed) || (resource.passed_checks ?? []).includes(qualificationVersion.trim());
              return <tr key={resource.resource_id}>
                <td><strong>{resource.name}</strong><small>{resource.provider} · {resource.access_method}</small><details><summary>{t("workspace.technicalDetails")}</summary><small>ID</small> <code>{resource.resource_id}</code>{resource.location && <small className="resources-location">{resource.location}</small>}{resource.checksum && <small className="resources-location">{t("common.fingerprint")}: {resource.checksum}</small>}</details></td>
                <td>{pretty(resource.resource_type)}</td><td>{resource.version}{!resource.checksum && <small>{t("resources.noChecksum")}</small>}</td><td>{resource.genome_build ?? "—"}</td>
                <td><span className={`badge ${statusClass(resource.status)}`}>{pretty(resource.status)}</span></td>
                <td><div className="resources-row-actions">
                  {isGlobalDiscovery ? <span className="badge neutral">{t("resources.globalDiscovery")}</span> : <>
                    {canStageRelease && <button className="secondary small" type="button" disabled={isBusy || busy === `stage-${resource.resource_id}`} onClick={() => void openStaging(resource)}>{t("resources.stageRelease")}</button>}
                    {["CANDIDATE","QUALIFIED"].includes(resource.status) && <button className="secondary small" type="button" disabled={isBusy || !may("qualify")} title={why("qualify")} onClick={() => void runQualification(resource)}>{isBusy ? t("resources.working") : t("resources.qualify")}</button>}
                    {["QUALIFIED","ACTIVE"].includes(resource.status) && <button className="secondary small" type="button" disabled={isBusy || !may("requestApproval") || !checked} title={why("requestApproval") ?? (checked ? undefined : t("resources.checkFirst"))} onClick={() => void requestApproval(resource)}>{t("resources.requestApproval")}</button>}
                    {resource.status !== "ACTIVE" && ["QUALIFIED","APPROVED"].includes(resource.status) && <button className="secondary small" type="button" disabled={isBusy || !may("activate")} title={why("activate")} onClick={() => void activate(resource)}>{t("resources.activate")}</button>}
                    {resource.status === "ACTIVE" && <button className="secondary small" type="button" disabled={isBusy || !may("activate")} title={why("activate")} onClick={() => void retire(resource)}>{t("resources.retire")}</button>}
                  </>}
                </div>
                {isGlobalDiscovery && <details className="resources-qualification-result"><summary>{t("resources.globalDiscoveryDetails")}</summary><p className="muted">{t("resources.globalDiscoveryNotice")}</p><pre>{JSON.stringify({ source_contract: sourceContract, discovery_provider: resource.metadata?.discovery_provider, release_metadata: resource.metadata }, null, 2)}</pre></details>}
                {result && <details className="resources-qualification-result"><summary>{t("resources.qualificationResult")}: {result.passed ? "PASS" : "BLOCKED"}</summary><pre>{JSON.stringify({ outcome: result.outcome, activation_blockers: result.activation_blockers, checks: result.checks }, null, 2)}</pre></details>}
                </td>
              </tr>;
            })}</tbody></table></div>}
      </section>

      {stageOpenResourceId && resourcesById.get(stageOpenResourceId) && <section className="panel resources-staging-panel">
        {(() => {
          const resource = resourcesById.get(stageOpenResourceId)!;
          const rows = stagingRows[stageOpenResourceId] ?? [];
          const busyStage = busy === `stage-${resource.resource_id}`;
          return <>
            <div className="panel-head"><div><p className="eyebrow">{t("resources.stagingRecords")}</p><h2>{resource.name} · {resource.version}</h2><p className="muted">{t("resources.stagingPolicy")}</p></div><button className="secondary" type="button" onClick={() => setStageOpenResourceId(null)}>{t("cases.back")}</button></div>
            <div className="resources-staging-config"><span><strong>{t("resources.resourceCacheRoot")}:</strong> {String(stagingConfig?.organization_resource_root ?? stagingConfig?.resource_cache_root ?? "—")}</span><span><strong>{t("resources.allowedHosts")}:</strong> {(stagingConfig?.allowed_publisher_hosts ?? []).join(", ") || t("resources.remoteStagingDisabled")}</span><span><strong>{t("resources.localSourceRoots")}:</strong> {(stagingConfig?.local_source_roots ?? []).join(", ") || t("resources.localStagingDisabled")}</span><span><strong>{t("resources.maxReleaseSize")}:</strong> {stagingConfig?.max_remote_bytes ? formatBytes(Number(stagingConfig.max_remote_bytes)) : "—"}</span></div>
            <div className="resources-staging-form">
              <label>{t("resources.sourceUrl")}<input value={stagingForm.source_uri} onChange={e => setStagingForm(s => ({ ...s, source_uri: e.target.value }))} /></label>
              <label>{t("resources.expectedSize")}<input inputMode="numeric" type="number" min="1" required value={stagingForm.expected_size_bytes} onChange={e => setStagingForm(s => ({ ...s, expected_size_bytes: e.target.value }))} /></label>
              <label>{t("resources.expectedSha256")}<input required value={stagingForm.expected_sha256} onChange={e => setStagingForm(s => ({ ...s, expected_sha256: e.target.value }))} /></label>
              <button className="primary" type="button" disabled={busyStage || !stagingEnabledFor(resource)} onClick={() => void prepareStaging(resource)}>{busyStage ? t("resources.working") : t("resources.prepareStaging")}</button>
            </div>
            {!stagingEnabledFor(resource) && <p className="notice">{t(resource.access_method === "HTTPS" ? "resources.remoteStagingDisabled" : "resources.localStagingDisabled")}</p>}
            {!rows.length ? <div className="empty"><strong>{t("resources.noStagingRecords")}</strong></div> : <div className="resources-staging-list">{rows.map(record => {
              const dispatchStatus = String(record.dispatch?.status ?? "").toUpperCase();
              const active = ["QUEUING","PUBLISHED","RUNNING"].includes(dispatchStatus);
              return <article className="resources-staging-row" key={record.staging_id}>
                <div className="resources-staging-row-head"><div><strong>{pretty(record.status)}</strong><small>{t("resources.attempt")} {record.attempt ?? 0} · {record.staging_id}</small></div><span className={`badge ${record.status === "STAGED" ? "success" : ["PREFLIGHT_FAILED","INTEGRITY_FAILED","INVALID"].includes(record.status) ? "danger" : "neutral"}`}>{pretty(dispatchStatus || record.status)}</span></div>
                <div className="resources-staging-metrics"><span><small>{t("resources.storageRequired")}</small><strong>{formatBytes(record.storage_preflight?.required_bytes ?? record.expected_size_bytes)}</strong></span><span><small>{t("resources.storageAvailable")}</small><strong>{formatBytes(record.storage_preflight?.available_bytes)}</strong></span><span><small>{t("resources.observedSize")}</small><strong>{formatBytes(record.observed_size_bytes)}</strong></span></div>
                {record.error_message && <p className="notice error-notice">{record.error_code}: {record.error_message}</p>}
                {record.observed_sha256 && <details><summary>{t("resources.observedSha256")}</summary><code>{record.observed_sha256}</code></details>}
                {record.status === "READY_TO_STAGE" && !active && <button className="primary small" type="button" disabled={busyStage} onClick={() => void executeStaging(resource, record)}>{busyStage ? t("resources.working") : t("resources.executeStaging")}</button>}
                {record.status === "STAGED" && <p className="muted">{t("resources.stagingCompleted")}</p>}
              </article>;
            })}</div>}
          </>;
        })()}
      </section>}

      <section className="panel resources-approvals-panel">
        <div className="panel-head"><div><p className="eyebrow">{t("resources.pendingApprovals")}</p><h2>{approvals.length} {t("resources.pendingCount")}</h2></div></div>
        <label className="resources-reason-field">{t("resources.reason")}<input value={decisionReason} onChange={e => setDecisionReason(e.target.value)} placeholder={t("resources.decisionPlaceholder")} /></label>
        {!approvals.length ? <div className="empty"><strong>{t("resources.noApprovals")}</strong></div> :
          <div className="resources-approval-list">{approvals.map(approval => {
            const resource = resourcesById.get(approval.resource_id);
            return <article className="resources-approval-row" key={approval.approval_id}>
              <div><strong>{resource?.name ?? approval.resource_id}</strong><p>{resource ? `${resource.provider} · ${resource.version} · ${pretty(resource.resource_type)}` : approval.qualification_id}</p><small>{t("resources.qualification")} {approval.qualification_id} · v{approval.version}</small></div>
              <div className="resources-row-actions">
                <button className="primary small" disabled={busy === approval.approval_id || !may("decide")} title={why("decide")} onClick={() => void decideApproval(approval, "APPROVED")}>{t("resources.approve")}</button>
                <button className="secondary small" disabled={busy === approval.approval_id || !may("decide")} title={why("decide")} onClick={() => void decideApproval(approval, "DEFERRED")}>{t("resources.defer")}</button>
                <button className="danger-button small" disabled={busy === approval.approval_id || !may("decide")} title={why("decide")} onClick={() => void decideApproval(approval, "REJECTED")}>{t("resources.reject")}</button>
              </div>
            </article>;
          })}</div>}
      </section>

      <section className="panel resources-profiles-panel">
        <div className="panel-head"><div><p className="eyebrow">{t("resources.profiles")}</p><h2>{PROFILE_ROWS.length} {t("resources.supportedProfiles")}</h2></div></div>
        <p className="muted">{t("resources.profileHelp")}</p>
        <div className="resources-table-wrap"><table className="resources-table"><thead><tr><th>{t("resources.profileId")}</th><th>{t("resources.assay")}</th><th>{t("resources.build")}</th><th>{t("resources.requiredCapabilities")}</th></tr></thead><tbody>{PROFILE_ROWS.map(profile => <tr key={profile.id}><td><strong>{profile.id}</strong></td><td>{profile.scope}</td><td>{profile.build}</td><td>{profile.required.split(" · ").map(capability => <span className="resource-capability" key={capability}>{pretty(capability)}</span>)}</td></tr>)}</tbody></table></div>
      </section>
      </details>
    </div>
  );
}
