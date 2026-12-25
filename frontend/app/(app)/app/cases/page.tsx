"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { getAccessToken } from "../../../../lib/auth-client";
import { API_BASE } from "../../../../lib/api-base";
import { useLanguage } from "../../../../lib/i18n";
import { selectCaseInputArtifacts, selectPrimaryAfterUpload, uploadValidationMessage } from "../../../../lib/case-artifacts.mjs";
import { uiLocale } from "../../../../lib/locale";
import { CHUNKED_UPLOAD_THRESHOLD, uploadCaseFile } from "../../../../lib/chunked-upload";
import { CallerAcceptance } from "../../../../components/caller-acceptance";
import { downloadArtifact } from "../../../../lib/download-artifact";
import { FileCheck } from "../../../../components/file-check";
import { vcfSampleNames } from "../../../../lib/vcf-header.mjs";
import { LabStorageImport } from "../../../../components/lab-storage-import";

type CaseSummary = {
  case_id: string;
  case_identifier: string;
  status: string;
  priority?: string;
  language: string;
  clinical_context: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
  analyses?: Array<{
    analysis_id: string;
    status: string;
    analysis_type?: string;
    workflow_id?: string;
    workflow_version?: string;
    reference_build?: string;
    created_at?: string;
  }>;
  specimens: Array<{
    specimen_id: string;
    specimen_identifier: string;
    specimen_type?: string | null;
    metadata?: Record<string, unknown>;
  }>;
};

type Artifact = {
  artifact_id: string;
  filename: string;
  artifact_type: string;
  size_bytes: number;
  sha256: string;
  genome_build?: string | null;
  specimen_id?: string | null;
  paired_artifact_id?: string | null;
  validation_status: string;
  workflow_eligibility?: string | null;
  metadata?: Record<string, unknown>;
};



const stepKeys = ["workflow.case", "workflow.specimen", "workflow.variantFile", "workflow.index", "workflow.review"] as const;

async function apiFetch(path: string, init?: RequestInit) {
  const token = await getAccessToken();

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.headers ?? {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });

  const text = await response.text();

  let body: any = null;

  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }

  if (!response.ok) {
    throw new Error(
      typeof body === "object" && body?.detail
        ? String(body.detail)
        : `HTTP ${response.status}`,
    );
  }

  return body;
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;

  if (bytes < 1024 ** 2) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }

  if (bytes < 1024 ** 3) {
    return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  }

  return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
}

// Stored in English whatever the language of the page, so that every page and report can show it in its own language.
const SPECIMEN_TYPES = { Blood: "cases.blood", Saliva: "cases.saliva", Buccal: "cases.buccal", Tissue: "cases.tissue", Other: "cases.other" } as const;

export default function Cases() {
  const { label: pretty } = useLanguage();
  const { language, t } = useLanguage();
  const [step, setStep] = useState(0);
  const [intakeOpen, setIntakeOpen] = useState(false);
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [loadingCases, setLoadingCases] = useState(false);
  const [caseIdentifier, setCaseIdentifier] = useState("");
  const [indication, setIndication] = useState("");
  const [caseId, setCaseId] = useState("");
  const [caseData, setCaseData] = useState<CaseSummary | null>(null);
  const [specimenIdentifier, setSpecimenIdentifier] = useState("");
  const [specimenType, setSpecimenType] = useState("Blood");
  const [vcfSampleName, setVcfSampleName] = useState("");
  const [specimenId, setSpecimenId] = useState("");
  const [build, setBuild] = useState("GRCh38");
  const [variantFile, setVariantFile] = useState<File | null>(null);
  const [primaryArtifact, setPrimaryArtifact] = useState<Artifact | null>(null);
  const [indexFile, setIndexFile] = useState<File | null>(null);
  const [indexArtifact, setIndexArtifact] = useState<Artifact | null>(null);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [pickedFile, setPickedFile] = useState<File | null>(null);
  const [fileSamples, setFileSamples] = useState<string[]>([]);

  const startNewCase = () => {
    setIntakeOpen(true); setStep(0); setCaseId(""); setCaseData(null);
    setCaseIdentifier(""); setIndication(""); setSpecimenIdentifier(""); setVcfSampleName(""); setSpecimenId("");
    setVariantFile(null); setPrimaryArtifact(null); setIndexFile(null); setIndexArtifact(null); setArtifacts([]);
    setPickedFile(null); setFileSamples([]); setMessage(""); setError("");
  };

  const readSamples = async (file: File | null) => {
    if (!file) return;
    setError("");
    const names = await vcfSampleNames(file).catch(() => []);
    setPickedFile(file); setFileSamples(names);
    if (names.length === 1) setVcfSampleName(names[0]);
    if (!names.length) setError(t("cases.noSampleInFile"));
  };

  const validPrimary = primaryArtifact?.validation_status === "VALID";

  const canContinue = useMemo(() => {
    if (step === 0) return Boolean(caseId);
    if (step === 1) return Boolean(specimenId);
    if (step === 2) return Boolean(primaryArtifact);

    return true;
  }, [step, caseId, specimenId, primaryArtifact]);

  const loadCases = async () => {
    setLoadingCases(true);
    try {
      const rows = await apiFetch("/cases");
      setCases(Array.isArray(rows) ? rows : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("cases.actionFailed"));
    } finally {
      setLoadingCases(false);
    }
  };

  const loadExistingCase = async (id: string) => {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const [data, files] = await Promise.all([
        apiFetch(`/cases/${id}`),
        apiFetch(`/cases/${id}/artifacts`),
      ]);
      const specimens = Array.isArray(data.specimens) ? data.specimens : [];
      const artifactRows = Array.isArray(files) ? files : [];
      const { primary, index, specimenId: selectedSpecimenId } = selectCaseInputArtifacts(
        artifactRows,
        specimens,
      ) as { primary: Artifact | null; index: Artifact | null; specimenId: string };
      const latestAnalysis = Array.isArray(data.analyses) && data.analyses.length
        ? data.analyses[0]
        : null;

      setCaseId(data.case_id);
      setCaseIdentifier(data.case_identifier ?? "");
      setIndication(String(data.clinical_context?.indication ?? ""));
      setCaseData(data);
      setArtifacts(artifactRows);
      setSpecimenId(selectedSpecimenId);
      setPrimaryArtifact(primary);
      setIndexArtifact(index);
      setBuild(primary?.genome_build ?? "GRCh38");
      setVariantFile(null);
      setIndexFile(null);

      window.localStorage.setItem("siraloom.case_id", data.case_id);
      window.localStorage.setItem("siraloom.case_identifier", data.case_identifier);
      if (latestAnalysis?.analysis_id) {
        window.localStorage.setItem("siraloom.analysis_id", latestAnalysis.analysis_id);
      }

      // A LIMS order names the specimen but not the sample in the VCF: the laboratory completes it first.
      const incomplete = specimens.find((s: any) => !s.metadata?.vcf_sample_name);
      if (incomplete) { setSpecimenIdentifier(String(incomplete.specimen_identifier ?? "")); setSpecimenType(String(incomplete.specimen_type ?? "") || specimenType); }
      if (!specimens.length || (incomplete && !primary)) setStep(1);
      else if (!primary) setStep(2);
      else setStep(4);

      setMessage(`${t("caseTabs.label")}: ${data.case_identifier}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : t("cases.loadFailed"));
    } finally {
      setBusy(false);
    }
  };

  const refreshCase = async (id = caseId) => {
    if (!id) return;

    const [data, files] = await Promise.all([
      apiFetch(`/cases/${id}`),
      apiFetch(`/cases/${id}/artifacts`),
    ]);

    setCaseData(data);
    setArtifacts(files);
    const rows: Artifact[] = Array.isArray(files) ? files : [];
    setPrimaryArtifact((current) => {
      if (!current) return current;
      const latest = rows.find((row) => row.artifact_id === current.artifact_id);
      return latest ? { ...current, ...latest, filename: latest.filename ?? current.filename } : current;
    });
    setIndexArtifact((current) => {
      if (!current) return current;
      const latest = rows.find((row) => row.artifact_id === current.artifact_id);
      return latest ? { ...current, ...latest, filename: latest.filename ?? current.filename } : current;
    });

    const specimen = data.specimens?.[0];

    if (specimen && !specimenId) {
      setSpecimenId(specimen.specimen_id);
    }
  };

  useEffect(() => {
    loadCases();
    // "Complete the case" on the page of a case comes here with its number.
    const wanted = new URLSearchParams(window.location.search).get("continue");
    if (wanted) { setIntakeOpen(true); void loadExistingCase(wanted); }
  }, []);

  const orderedSpecimen = caseData?.specimens?.find((s) => !s.metadata?.vcf_sample_name) ?? null;
  const primaryStatus = primaryArtifact?.validation_status;
  useEffect(() => {
    if (!caseId || !primaryArtifact || !["PENDING", "VALIDATING", "QUEUED"].includes(String(primaryStatus))) return;
    const timer = window.setInterval(() => {
      refreshCase().catch(() => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [caseId, primaryArtifact?.artifact_id, primaryStatus]);

  useEffect(() => {
    if (!primaryArtifact || step !== 2) return;
    if (primaryStatus === "VALID") {
      setMessage(`${t("cases.upload")} ${t("cases.validatedSuccessfully")}`);
      loadCases();
    } else if (primaryStatus === "INVALID") {
      setMessage(`${t("cases.upload")} ${t("cases.failedValidation")}`);
    }
  }, [primaryStatus]);

  useEffect(() => {
    if (caseId) {
      refreshCase().catch((e) =>
        setError(e instanceof Error ? e.message : t("cases.loadFailed")),
      );
    }
  }, [caseId]);

  const createCase = async (event: FormEvent) => {
    event.preventDefault();

    setBusy(true);
    setError("");
    setMessage("");

    try {
      const result = await apiFetch("/cases", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          case_identifier: caseIdentifier.trim(),
          language,
          clinical_context: {
            indication: indication.trim(),
          },
        }),
      });

      setCaseId(result.case_id);
      window.localStorage.setItem("siraloom.case_id", result.case_id);
      window.localStorage.setItem("siraloom.case_identifier", result.case_identifier);
      window.localStorage.removeItem("siraloom.analysis_id");

      setMessage(
        result.created
          ? t("cases.created")
          : t("cases.loaded"),
      );

      await loadCases();
      setStep(1);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : t("cases.createFailed"),
      );
    } finally {
      setBusy(false);
    }
  };

  const createSpecimen = async () => {
    if (!caseId || !specimenIdentifier.trim() || !vcfSampleName.trim()) {
      setError(t("cases.specimenRequired"));
      return;
    }

    setBusy(true);
    setError("");

    try {
      const result = await apiFetch(`/cases/${caseId}/specimens`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          specimen_identifier: specimenIdentifier.trim(),
          specimen_type: specimenType,
          vcf_sample_name: vcfSampleName.trim(),
          ...(orderedSpecimen ? { completes_specimen_id: orderedSpecimen.specimen_id } : {}),
        }),
      });

      const createdSpecimenId = result.specimen_id;

      // A relative registered afterwards must not become the patient of the file.
      const patientSpecimenId = specimenId || createdSpecimenId;
      setSpecimenIdentifier("");
      setVcfSampleName("");
      setMessage(t("cases.specimenSaved"));

      await refreshCase();
      setSpecimenId(patientSpecimenId);
      await loadCases();

      setStep(2);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : t("cases.specimenFailed"),
      );
    } finally {
      setBusy(false);
    }
  };

  const upload = async (
    selected: File,
    isIndex = false,
    selectedSpecimenId = specimenId,
  ) => {
    if (!caseId) return;

    if (!isIndex && !selectedSpecimenId) {
      setError(t("cases.specimenHelp"));
      return;
    }

    setBusy(true);
    setError("");

    setMessage(
      isIndex
        ? t("cases.uploadingIndex")
        : t("cases.uploadingVcf"),
    );

    try {
      const fields: Record<string, string> = isIndex
        ? { paired_artifact_id: primaryArtifact!.artifact_id }
        : { specimen_id: selectedSpecimenId, genome_build: build };

      const result = await uploadCaseFile(apiFetch, caseId, selected, fields, {}, (sent, total) => {
        if (total > CHUNKED_UPLOAD_THRESHOLD) setMessage(`${isIndex ? t("cases.uploadingIndex") : t("cases.uploadingVcf")} ${Math.floor((sent / total) * 100)}%`);
      });

      const artifact: Artifact = {
        ...result,
        filename: selected.name,
        artifact_type: result.artifact_type,
        metadata: {
          validation: result.validation,
        },
      };

      if (isIndex) {
        setIndexArtifact(artifact);
      } else {
        const nextPrimary = selectPrimaryAfterUpload(primaryArtifact, artifact);
        setPrimaryArtifact(nextPrimary);
        if (nextPrimary?.artifact_id === artifact.artifact_id) {
          // Any previous index was paired to the old primary artifact.
          setIndexArtifact(null);
          setIndexFile(null);
        }
      }

      setMessage(["PENDING", "VALIDATING", "QUEUED"].includes(String(result.validation_status)) ? `${isIndex ? t("cases.indexLabel") : t("cases.upload")} · ${t("cases.validationInProgress")}` : uploadValidationMessage({
        status: result.validation_status,
        label: isIndex ? t("cases.indexLabel") : t("cases.upload"),
        successText: t("cases.validatedSuccessfully"),
        warningLabel: t("cases.validationWarnings"),
        failureText: t("cases.failedValidation"),
        warnings: result.validation?.warnings,
        errors: result.validation?.errors,
      }));

      await refreshCase();

      if (!isIndex && result.validation_status === "VALID") {
        setStep(3);
      }

      if (isIndex) {
        setStep(4);
      }
    } catch (e) {
      setError(
        e instanceof Error ? e.message : t("cases.uploadFailed"),
      );
    } finally {
      setBusy(false);
    }
  };

  const chooseVariant = (file: File | null) => {
    setVariantFile(file);

    if (file) {
      upload(file, false, specimenId);
    }
  };

  const chooseIndex = (file: File | null) => {
    setIndexFile(file);

    if (file && primaryArtifact) {
      upload(file, true);
    }
  };

  return (
    <div className="case-wizard-page">
      <header className="page-heading">
        <div>
          <h1>{t("cases.title")}</h1>
        </div>
        <div className="case-overview-actions">
          <button className="secondary" onClick={loadCases} disabled={loadingCases}>
            {loadingCases ? t("cases.refreshing") : t("cases.refresh")}
          </button>
          <button className="primary" type="button" onClick={() => { startNewCase(); }}>
            {t("cases.newCase")}
          </button>
        </div>
      </header>

      {!intakeOpen && <section className="panel existing-cases-panel">
        {!cases.length ? (
          <div className="empty">
            <strong>{(loadingCases ? t("cases.refreshing") : t("cases.none"))}</strong>
          </div>
        ) : (
          <table className="sl-table">
            <thead><tr><th>{t("dashboard.colCase")}</th><th>{t("dashboard.colStatus")}</th><th>{t("dashboard.colSpecimens")}</th><th>{t("dashboard.colAnalysis")}</th><th>{t("dashboard.lastUpdated")}</th><th /></tr></thead>
            <tbody>
            {cases.map((item) => {
              const latestAnalysis = item.analyses?.[0];
              const intakeIncomplete = ["DRAFT", "SPECIMEN_REGISTERED", "ARTIFACT_UPLOADED", "VALIDATING", "INVALID"].includes(String(item.status).toUpperCase()) || !(item.specimens?.length);
              return (
                <tr key={item.case_id}>
                  <td><Link href={`/app/cases/${item.case_id}`}><strong>{item.case_identifier}</strong></Link>{item.priority === "URGENT" && <span className="badge-urgent">{t("caseTabs.urgent")}</span>}{(item as any).order_cancelled && <span className="badge-urgent">{t("order.cancelled")}</span>}</td>
                  <td>{pretty((item as any).stage ?? item.status)}</td>
                  <td>{item.specimens?.length ?? 0}</td>
                  <td>{latestAnalysis ? pretty(latestAnalysis.status) : <span className="muted">—</span>}</td>
                  <td className="muted">{formatCaseDate(item.updated_at ?? item.created_at)}</td>
                  <td className="row-actions">
                    {intakeIncomplete && <button type="button" className="text-button" disabled={busy} onClick={() => { setIntakeOpen(true); void loadExistingCase(item.case_id); }}>{t("cases.continueIntake")}</button>}
                    <Link className="operations-open-link" href={`/app/cases/${item.case_id}`}>{t("dashboard.open")}</Link>
                  </td>
                </tr>
              );
            })}
            </tbody>
          </table>
        )}
      </section>}

      {intakeOpen && <>
      <div className="intake-head"><button type="button" className="text-button" onClick={() => setIntakeOpen(false)}>← {t("cases.allCases")}</button></div>
      <div className="wizard-steps">
        {stepKeys.map((key, i) => (
          <div
            className={`wizard-step ${
              i === step ? "current" : ""
            } ${i < step ? "done" : ""}`}
            key={key}
          >
            <span>{i + 1}</span>
            <strong>{t(key)}</strong>
          </div>
        ))}
      </div>

      {message && (
        <div className="notice success-notice">
          {message}
        </div>
      )}

      {error && (
        <div className="notice error-notice">
          <strong>{t("cases.actionFailed")}</strong>
          <span>{error}</span>
        </div>
      )}

      <section className="panel wizard-card">
        {step === 0 && (
          <form onSubmit={createCase}>
            <p className="eyebrow">{t("cases.phaseOneStep")}</p>

            <h2>{t("cases.info")}</h2>


            <div className="form-grid">
              <label>
                {t("cases.caseIdentifier")}
                <input
                  value={caseIdentifier}
                  onChange={(e) => setCaseIdentifier(e.target.value)}
                  placeholder={t("cases.identifierPlaceholder")}
                  required
                />
              </label>

              <label className="span-2">
                {t("cases.clinicalIndication")}
                <textarea
                  value={indication}
                  onChange={(e) => setIndication(e.target.value)}
                  rows={4}
                  placeholder={t("cases.indicationPlaceholder")}
                />
              </label>
            </div>

            <div className="actions-row">
              <button className="primary" disabled={busy}>
                {busy ? t("cases.creating") : t("cases.create")}
              </button>
            </div>
          </form>
        )}

        {step === 1 && (
          <div>
            <p className="eyebrow">{t("cases.phaseTwoStep")}</p>

            <h2>{t("cases.specimen")}</h2>
            {orderedSpecimen && <p className="muted">{t("cases.completeOrdered")}</p>}


            <div className="form-grid">
              <label>
                {t("cases.specimenIdentifier")}
                <input
                  value={specimenIdentifier}
                  onChange={(e) =>
                    setSpecimenIdentifier(e.target.value)
                  }
                  placeholder={t("cases.specimenPlaceholder")}
                />
              </label>

              <label>
                {t("cases.specimenType")}
                <select
                  value={specimenType}
                  onChange={(e) => setSpecimenType(e.target.value)}
                >
                  {!Object.keys(SPECIMEN_TYPES).includes(specimenType) && <option value={specimenType}>{specimenType}</option>}
                  {Object.entries(SPECIMEN_TYPES).map(([value, key]) => <option key={value} value={value}>{t(key)}</option>)}
                </select>
              </label>
              <label>
                {t("cases.vcfSampleName")}
                <input
                  value={vcfSampleName}
                  onChange={(e) => setVcfSampleName(e.target.value)}
                  placeholder={t("cases.vcfSampleName")}
                />
              </label>
            </div>
            <label className="dropzone file-picker">
              <span className="drop-icon">VCF</span>
              <div><strong>{pickedFile?.name ?? t("cases.readSampleName")}</strong><p>{t("cases.readSampleHelp")}</p></div>
              <input type="file" accept=".vcf,.gz,.bgz" onChange={(e) => void readSamples(e.target.files?.[0] ?? null)} />
            </label>
            {fileSamples.length > 1 && <p className="button-row">{t("cases.samplesInFile")} {fileSamples.map(name =>
              <button key={name} type="button" className={name === vcfSampleName ? "primary" : "secondary"} onClick={() => setVcfSampleName(name)}>{name}</button>)}</p>}

            <div className="actions-row">
              <button
                className="primary"
                onClick={createSpecimen}
                disabled={busy}
              >
                {busy ? t("cases.registering") : t(orderedSpecimen ? "cases.completeSpecimen" : "cases.specimen")}
              </button>
            </div>

            {caseData?.specimens?.length ? (
              <div className="mini-list">
                <strong>{t("cases.registered")}</strong>

                {caseData.specimens.map((s) => (
                  <button
                    key={s.specimen_id}
                    className={
                      specimenId === s.specimen_id
                        ? "selected-mini"
                        : "mini-row"
                    }
                    onClick={() => {
                      setSpecimenId(s.specimen_id);
                      setStep(2);
                    }}
                  >
                    <span>{s.specimen_identifier || t("cases.specimenUnnamed")}</span>
                    <small>
                      {s.specimen_type ? pretty(s.specimen_type) : t("cases.specimenNotSpecified")}
                    </small>
                    <small>
                      {t("cases.vcfSampleName")}: {String(s.metadata?.vcf_sample_name ?? t("workspace.sampleNameUnavailable"))}
                    </small>
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        )}

        {step === 2 && (
          <div>
            <p className="eyebrow">{t("cases.phaseThreeStep")}</p>

            <h2>{t("cases.upload")}</h2>

            <p className="muted">VCF · VCF.GZ · VCF.BGZ</p>

            <div className="form-grid" style={{ alignItems: "start" }}>
              <label>
                {t("cases.referenceGenome")}
                <select
                  value={build}
                  onChange={(e) => setBuild(e.target.value)}
                >
                  <option value="GRCh38">GRCh38</option>
                  <option value="GRCh37">GRCh37</option>
                </select>
                {build === "GRCh37" && <small style={{ textTransform: "none", letterSpacing: 0 }}>{t("cases.build37Help")}</small>}
              </label>

              <label>
                {t("cases.patientSpecimen")}
                <select
                  value={specimenId}
                  onChange={(e) => setSpecimenId(e.target.value)}
                >
                  {caseData?.specimens.map((s) => (
                    <option
                      key={s.specimen_id}
                      value={s.specimen_id}
                    >
                      {s.specimen_identifier || t("cases.specimenUnnamed")}{s.metadata?.vcf_sample_name ? ` · ${s.metadata.vcf_sample_name}` : ""}
                    </option>
                  ))}
                </select>
                {(caseData?.specimens.length ?? 0) > 1 && <small style={{ textTransform: "none", letterSpacing: 0 }}>{t("cases.patientSpecimenHelp")}</small>}
                <button type="button" className="text-button" onClick={() => setStep(1)}>
                  {t("cases.addSpecimen")}
                </button>
              </label>
            </div>

            <label className="dropzone file-picker">
              <span className="drop-icon">VCF</span>

              <div>
                <strong>
                  {variantFile?.name ?? t("cases.chooseVcf")}
                </strong>

              </div>

              <input
                type="file"
                accept=".vcf,.gz,.bgz"
                onChange={(e) =>
                  chooseVariant(e.target.files?.[0] ?? null)
                }
              />
            </label>

            {pickedFile && !primaryArtifact && <div className="button-row"><button type="button" className="primary" disabled={busy || !specimenId} onClick={() => chooseVariant(pickedFile)}>{t("cases.uploadPicked").replace("{name}", pickedFile.name)}</button></div>}

            <LabStorageImport
              apiFetch={apiFetch}
              caseId={caseId}
              fields={{ specimen_id: specimenId, genome_build: build }}
              disabled={busy || !specimenId}
              onImported={async (result, filename) => {
                const artifact: Artifact = { ...result, filename, artifact_type: result.artifact_type, metadata: { validation: result.validation } };
                const nextPrimary = selectPrimaryAfterUpload(primaryArtifact, artifact);
                setPrimaryArtifact(nextPrimary);
                if (nextPrimary?.artifact_id === artifact.artifact_id) { setIndexArtifact(null); setIndexFile(null); }
                setMessage(`${t("cases.upload")} · ${t("cases.validationInProgress")}`);
                await refreshCase();
              }}
            />

            {primaryArtifact && (
              <ArtifactCard artifact={primaryArtifact} t={t} />
            )}
          </div>
        )}

        {step === 3 && (
          <div>
            <p className="eyebrow">{t("cases.phaseFourOptionalIndex")}</p>

            <h2>{t("cases.index")}</h2>


            <label className="dropzone file-picker">
              <span className="drop-icon">IDX</span>

              <div>
                <strong>
                  {indexFile?.name ?? t("cases.chooseIndex")}
                </strong>

                <p>
                  {primaryArtifact?.filename}.tbi · {primaryArtifact?.filename}.csi
                </p>
              </div>

              <input
                type="file"
                accept=".tbi,.csi"
                onChange={(e) =>
                  chooseIndex(e.target.files?.[0] ?? null)
                }
              />
            </label>

            {indexArtifact && (
              <ArtifactCard artifact={indexArtifact} t={t} />
            )}
          </div>
        )}

        {step === 4 && (
          <div>
            <p className="eyebrow">{t("cases.phaseFiveReady")}</p>

            <h2>{t("cases.ready")}</h2>


            <div className="review-grid">
              <div>
                <span>{t("cases.case")}</span>
                <strong>
                  {caseData?.case_identifier ?? caseIdentifier}
                </strong>
              </div>

              <div>
                <span>{t("cases.specimenLabel")}</span>
                <strong>
                  {caseData?.specimens.find(
                    (s) => s.specimen_id === specimenId,
                  )?.specimen_identifier ?? "—"}
                </strong>
              </div>

              <div>
                <span>{t("cases.build")}</span>
                <strong>
                  {primaryArtifact?.genome_build ?? build}
                </strong>
              </div>

              <div>
                <span>{t("cases.primaryValidation")}</span>
                <strong>
                  {pretty(
                    primaryArtifact?.validation_status ?? "PENDING",
                  )}
                </strong>
              </div>

              <div>
                <span>{t("cases.indexLabel")}</span>
                <strong>
                  {indexArtifact
                    ? `${indexArtifact.filename} · ${pretty(
                        indexArtifact.validation_status,
                      )}`
                    : t("cases.notSupplied")}
                </strong>
              </div>

              <div>
                <span>{t("cases.caseState")}</span>
                <strong>{caseData?.status ? pretty(caseData.status) : "—"}</strong>
              </div>
            </div>

            {(((primaryArtifact?.metadata?.identity_warnings as Array<{ case_identifiers?: string[] }> | undefined) ?? [])[0]) ? (
              <div className="ready-callout warning-callout" role="alert">
                <strong>{t("cases.sameFileTitle")}</strong>
                <p>
                  {t("cases.sameFileExplain")}{" "}
                  {((primaryArtifact?.metadata?.identity_warnings as Array<{ case_identifiers?: string[] }>)[0].case_identifiers ?? []).join(", ")}
                </p>
              </div>
            ) : null}

            {validPrimary && primaryArtifact?.workflow_eligibility === "REVIEW_REQUIRED" ? (
              <CallerAcceptance artifact={primaryArtifact} onDone={() => refreshCase()} />
            ) : null}

            {validPrimary && primaryArtifact?.workflow_eligibility !== "REVIEW_REQUIRED" ? (
              <div className="ready-callout">
                <strong>{t("cases.readyAnalysis")}</strong>


                <Link
                  className="primary link-button"
                  href="/app/case/analysis"
                  onClick={() => {
                    if (caseId) {
                      window.localStorage.setItem("siraloom.case_id", caseId);
                      window.localStorage.setItem("siraloom.case_identifier", caseData?.case_identifier ?? caseIdentifier);
                      const latestAnalysis = caseData?.analyses?.[0];
                      if (latestAnalysis?.analysis_id) {
                        window.localStorage.setItem("siraloom.analysis_id", latestAnalysis.analysis_id);
                      }
                    }
                  }}
                >
                  {t("cases.openWorkspace")}
                </Link>
              </div>
            ) : !validPrimary && primaryArtifact && ["INVALID", "REJECTED", "FAILED"].includes(String(primaryArtifact.validation_status).toUpperCase()) ? (
              <div className="notice error-notice">
                {t("cases.invalidPrimaryShort")}
              </div>
            ) : null}

            <div className="artifact-list">
              {artifacts.map((a) => (
                <ArtifactCard key={a.artifact_id} artifact={a} t={t} />
              ))}
            </div>
          </div>
        )}

        {step > 0 && (
          <div className="wizard-footer">
            <button
              className="secondary"
              onClick={() =>
                setStep(Math.max(0, step - 1))
              }
            >
              {t("cases.back")}
            </button>

            {step < 2 && canContinue && (
              <button
                className="primary"
                onClick={() => setStep(step + 1)}
              >
                {t("cases.continue")}
              </button>
            )}

            {step === 2 &&
              primaryArtifact?.validation_status === "VALID" && (
                <button
                  className="primary"
                  onClick={() => setStep(3)}
                >
                  {t("cases.continueToIndex")}
                </button>
              )}

            {step === 3 && (
              <button
                className="primary"
                onClick={() => setStep(4)}
              >
                {t("cases.skipIndex")}
              </button>
            )}
          </div>
        )}
      </section>
      </>}
    </div>
  );
}

function formatCaseDate(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString(uiLocale());
}

type Moved = { records: number; moved: number; set_aside: number; now_reference: number; reasons: Record<string, number>; original_filename: string; original_artifact_id: string; set_aside_artifact_id: string };

/** A GRCh37 file was moved to GRCh38 at intake: how it went, and both files to download. */
function MovedBuild({ moved }: { moved?: unknown }) {
  const { t, label } = useLanguage();
  const m = moved as Moved | undefined;
  if (!m) return null;
  const n = (v: number) => v.toLocaleString(uiLocale());
  return <div className="ready-callout" role="status">
    <strong>{t("cases.movedTitle")}</strong>
    <p>{t("cases.movedExplain")}</p>
    <ul><li>{t("cases.movedCount")}: {n(m.moved)} / {n(m.records)}</li>
      {m.now_reference > 0 && <li>{t("cases.movedReference")}: {n(m.now_reference)}</li>}
      <li>{t("cases.movedAside")}: {n(m.set_aside)}{Object.entries(m.reasons ?? {}).length > 0 && <> ({Object.entries(m.reasons).map(([k, v]) => `${label(`MOVE_${k}`)}: ${n(v)}`).join(" · ")})</>}</li></ul>
    <p>{t("cases.movedUnseen")}</p>
    <div className="button-row">
      <button type="button" className="text-button" onClick={() => void downloadArtifact(m.original_artifact_id, m.original_filename)}>{t("cases.movedOriginal")}</button>
      {m.set_aside > 0 && <button type="button" className="text-button" onClick={() => void downloadArtifact(m.set_aside_artifact_id, "not-moved.vcf.gz")}>{t("cases.movedAsideFile")}</button>}
    </div></div>;
}

function ArtifactCard({ artifact, t }: { artifact: Artifact; t: ReturnType<typeof useLanguage>["t"] }) {
  const { label: pretty } = useLanguage();
  const valid = artifact.validation_status === "VALID";
  const validation = artifact.metadata?.validation;

  return (
    <div className="artifact-card">
      <div>
        <strong>{artifact.filename}</strong>

        <span>
          {artifact.artifact_type} ·{" "}
          {formatBytes(artifact.size_bytes)}
        </span>
      </div>

      <span
        className={`badge ${
          valid
            ? "success"
            : artifact.validation_status === "INVALID"
              ? "danger"
              : "neutral"
        }`}
      >
        {pretty(artifact.validation_status)}
      </span>

      <details><summary>{t("common.fingerprint")}</summary><code>{artifact.sha256}</code></details>

      {validation !== undefined && (
        <FileCheck validation={validation} />
      )}
      <MovedBuild moved={artifact.metadata?.moved_from_grch37} />
    </div>
  );
}
