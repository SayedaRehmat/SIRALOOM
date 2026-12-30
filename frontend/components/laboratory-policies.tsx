"use client";

import { LaneSetting } from "./lane-setting";
import { ReadViewerPolicy } from "./read-viewer-policy";
import { SignInPolicy } from "./sign-in-policy";
import { ReadLimitsPolicy } from "./read-limits-policy";
import { clinGenLofGenes } from "../lib/clingen-dosage.mjs";
import type { TranslationKey } from "../lib/messages";
import { useCallback, useEffect, useMemo, useState } from "react";
import { SettingBlock } from "./setting-block";
import { useLanguage } from "../lib/i18n";
import { uiLocale } from "../lib/locale";
import { GeneCriteriaForm, GeneList, type GeneEntry } from "./gene-criteria-editor";
import { savedMessage } from "../lib/settings-findings";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;
type Deviation = { field_id: string; status: string };
type Pipeline = { caller_profile_id: string; caller_version: string; accepted_deviations: Deviation[] };
type Policy = {
  policy_id: string; policy_key: string; version: number; status: string; value: any;
  sop_reference: string; reason: string; approved_by: string; approved_at: string | null;
};

const CALLER_PROFILES = ["dragen_snv_germline", "gatk_haplotypecaller", "deepvariant_germline"];
const DEVIATIONS = ["HEADER_DECLARED_PHRED_SCALE"];

const POLICY_NAMES: Record<string, TranslationKey> = {
  CASE_ACCESS: "policies.caseAccess", CNV_INTERPRETATION: "policies.cnv", MITOCHONDRIAL_INTERPRETATION: "policies.mito", GENE_COPY_INTERPRETATION: "policies.genes", REPEAT_EXPANSION_INTERPRETATION: "policies.repeats", REARRANGEMENT_INTERPRETATION: "policies.rearrangements", CHROMOSOME_NUMBER_INTERPRETATION: "policies.chromosomes", PHARMACOGENOMIC_INTERPRETATION: "policies.pgx", PHENOTYPE_RANKING: "policies.ranking", CALLER_PIPELINES: "policies.callerPipelines", CANDIDATE_SCOPE: "policies.candidateScope", READ_LIMITS: "policies.readLimits", SIGN_IN_SECURITY: "policies.signIn", READ_VIEWER: "policies.readViewer",
  REVIEW_INDEPENDENCE: "policies.independence", CLINGEN_DISEASE_CONTEXT: "policies.diseaseContext", REPORT_LABORATORY_IDENTITY: "policies.labIdentity",
  LOF_DISEASE_MECHANISM: "policies.lofTitle", GENE_LEVEL_CRITERIA: "policies.geneCriteriaTitle",
};

export function LaboratoryPolicies({ apiFetch, canEdit, group }: { apiFetch: ApiFetch; canEdit: boolean; group: string }) {
  const { t, label } = useLanguage();
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  const [profile, setProfile] = useState(CALLER_PROFILES[0]);
  const [version, setVersion] = useState("");
  const [deviationField, setDeviationField] = useState("GP");
  const [deviationStatus, setDeviationStatus] = useState(DEVIATIONS[0]);
  const [pipelineSop, setPipelineSop] = useState("");
  const [pipelineReason, setPipelineReason] = useState("");
  const [scopeMode, setScopeMode] = useState("CLINICAL_CANDIDATES");
  const [scopeAf, setScopeAf] = useState("0.05");
  const [scopeSop, setScopeSop] = useState("");
  const [scopeReason, setScopeReason] = useState("");
  const [independentApproval, setIndependentApproval] = useState(false);
  const [independentSignout, setIndependentSignout] = useState(false);
  const [rankingMode, setRankingMode] = useState("ALL_SPECIES");
  const [rankingSop, setRankingSop] = useState("");
  const [rankingReason, setRankingReason] = useState("");
  const [accessMode, setAccessMode] = useState("ASSIGNED_ONLY");
  const [accessSop, setAccessSop] = useState("");
  const [accessReason, setAccessReason] = useState("");
  const [indepSop, setIndepSop] = useState("");
  const [indepReason, setIndepReason] = useState("");
  const [diseaseMode, setDiseaseMode] = useState("REQUIRE_CASE_DISEASE");
  const [diseaseSop, setDiseaseSop] = useState("");
  const [diseaseReason, setDiseaseReason] = useState("");
  const [labIdentity, setLabIdentity] = useState<Record<string, string>>({});
  const [labSop, setLabSop] = useState("");
  const [lofGenes, setLofGenes] = useState<Array<{ gene: string; basis: string; reference: string }>>([]);
  const [lofSop, setLofSop] = useState("");
  const [lofReason, setLofReason] = useState("");
  const [geneCriteria, setGeneCriteria] = useState<GeneEntry[]>([]);
  const [geneSop, setGeneSop] = useState("");
  const [geneReason, setGeneReason] = useState("");
  const [labReason, setLabReason] = useState("");

  const [ready, setReady] = useState(false);   // typing before the saved values arrive would be overwritten by them
  const load = useCallback(async () => {
    try { setPolicies(await apiFetch("/laboratory-policies") ?? []); setReady(true); }
    catch (e) { setMessage(e instanceof Error ? e.message : t("policies.loadFailed")); }
  }, [apiFetch, t]);
  // "Open" on the overview leads to one setting; it can be reached only when the page is complete.
  const loaded = policies.length;
  useEffect(() => { setMessage(""); }, [group]);   // what was saved on one tab is not shown on the next
  useEffect(() => {
    const timer = window.setTimeout(() => { if (window.location.hash) { const place = document.getElementById(window.location.hash.slice(1)); if (place instanceof HTMLDetailsElement) place.open = true; place?.scrollIntoView({ block: "start" }); } }, 600);
    return () => window.clearTimeout(timer);
  }, [loaded, group]);
  useEffect(() => { void load(); }, [load]);

  const active = (key: string) => policies.find((p) => p.policy_key === key && p.status === "ACTIVE");
  const callerPolicy = active("CALLER_PIPELINES");
  const scopePolicy = active("CANDIDATE_SCOPE");
  const rankingPolicy = active("PHENOTYPE_RANKING");
  const accessPolicy = active("CASE_ACCESS");
  const cnvPolicy = active("CNV_INTERPRETATION");
  const mitoPolicy = active("MITOCHONDRIAL_INTERPRETATION");
  const genesPolicy = active("GENE_COPY_INTERPRETATION");
  const repeatsPolicy = active("REPEAT_EXPANSION_INTERPRETATION");
  const pgxPolicy = active("PHARMACOGENOMIC_INTERPRETATION");
  const chromosomesPolicy = active("CHROMOSOME_NUMBER_INTERPRETATION");
  const rearrangementsPolicy = active("REARRANGEMENT_INTERPRETATION");
  const independencePolicy = active("REVIEW_INDEPENDENCE");
  const diseasePolicy = active("CLINGEN_DISEASE_CONTEXT");
  const identityPolicy = active("REPORT_LABORATORY_IDENTITY");
  const lofPolicy = active("LOF_DISEASE_MECHANISM");
  const geneCriteriaPolicy = active("GENE_LEVEL_CRITERIA");
  async function loadGeneCriteriaFile(file: File | undefined) {
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const genes = Array.isArray(parsed?.genes) ? parsed.genes : [];
      if (!genes.length) { setMessage(t("settings.fileNotRead")); return; }
      setGeneCriteria(genes);
      setMessage(t("policies.lofLoaded").replace("{count}", String(genes.length)));
    } catch { setMessage(t("settings.fileNotRead")); }
  }
  const [newLof, setNewLof] = useState({ gene: "", basis: "", reference: "" });
  // Adding one gene keeps the approved list; the director still approves the new version below.
  function addLofGene() {
    const entry = { gene: newLof.gene.trim(), basis: newLof.basis.trim(), reference: newLof.reference.trim() };
    const start = lofGenes.length ? lofGenes : (lofPolicy?.value?.genes ?? []);
    const next = [...start.filter((g: any) => g.gene !== entry.gene), entry];
    setLofGenes(next); setNewLof({ gene: "", basis: "", reference: "" });
    setMessage(t("policies.lofLoaded").replace("{count}", String(next.length)));
  }
  const approvedLof: GeneEntry[] = lofPolicy?.value?.genes ?? [];
  const approvedCriteria: GeneEntry[] = geneCriteriaPolicy?.value?.genes ?? [];
  const addGeneCriteria = (entry: GeneEntry) => setGeneCriteria(cur => [...(cur.length ? cur : approvedCriteria).filter(g => g.gene !== entry.gene), entry]);
  const [lofRecessive, setLofRecessive] = useState(false);
  async function loadLofFile(file: File | undefined) {
    if (!file) return;
    try {
      const text = await file.text();
      const clinGen = clinGenLofGenes(text, { recessive: lofRecessive });
      const parsed = clinGen ? null : JSON.parse(text);
      const genes = clinGen ?? (Array.isArray(parsed?.genes) ? parsed.genes : []);
      if (!genes.length) { setMessage(t("policies.lofNone")); return; }
      setLofGenes(genes);
      setMessage(t("policies.lofLoaded").replace("{count}", String(genes.length)));
    } catch { setMessage(t("settings.fileNotRead")); }
  }
  useEffect(() => {
    if (!identityPolicy) return;
    const value = identityPolicy.value ?? {};
    setLabIdentity({
      laboratory_name: value.laboratory_name ?? "", address: value.address ?? "", contact: value.contact ?? "",
      director: value.director ?? "", accreditations: (value.accreditations ?? []).join("\n"),
      methodology_statement: value.methodology_statement ?? "", negative_result_statement: value.negative_result_statement ?? "",
    });
  }, [identityPolicy]);
  const identityField = (key: string) => (e: { target: { value: string } }) => setLabIdentity((cur) => ({ ...cur, [key]: e.target.value }));
  function identityValue() {
    const { accreditations = "", ...rest } = labIdentity;
    return { ...rest, accreditations: accreditations.split("\n").map((a) => a.trim()).filter(Boolean) };
  }
  useEffect(() => {
    if (diseasePolicy) setDiseaseMode(String(diseasePolicy.value?.mode ?? "REQUIRE_CASE_DISEASE"));
  }, [diseasePolicy]);
  useEffect(() => { if (rankingPolicy) setRankingMode(String(rankingPolicy.value?.mode ?? "ALL_SPECIES")); }, [rankingPolicy]);
  useEffect(() => { if (accessPolicy) setAccessMode(String(accessPolicy.value?.mode ?? "ASSIGNED_ONLY")); }, [accessPolicy]);
  useEffect(() => {
    if (!independencePolicy) return;
    setIndependentApproval(Boolean(independencePolicy.value?.classification_approval));
    setIndependentSignout(Boolean(independencePolicy.value?.report_signout));
  }, [independencePolicy]);
  const pipelines: Pipeline[] = useMemo(() => callerPolicy?.value?.pipelines ?? [], [callerPolicy]);

  useEffect(() => {
    if (!scopePolicy) return;
    setScopeMode(String(scopePolicy.value?.mode ?? "CLINICAL_CANDIDATES"));
    setScopeAf(String(scopePolicy.value?.max_population_frequency ?? "0.05"));
  }, [scopePolicy]);

  async function save(key: string, value: any, sop: string, reason: string) {
    setSaving(true); setMessage("");
    try {
      const result = await apiFetch(`/laboratory-policies/${key}`, { method: "PUT", body: JSON.stringify({ value, sop_reference: sop.trim(), reason: reason.trim() }) });
      setMessage(savedMessage(t("policies.saved"), result));
      await load();
      return true;
    } catch (e) { setMessage(e instanceof Error ? e.message : t("policies.saveFailed")); return false; }
    finally { setSaving(false); }
  }

  async function addPipeline() {
    if (!version.trim()) { setMessage(t("policies.versionRequired")); return; }
    const next: Pipeline[] = [
      ...pipelines.filter((p) => !(p.caller_profile_id === profile && p.caller_version === version.trim())),
      { caller_profile_id: profile, caller_version: version.trim(),
        accepted_deviations: deviationField.trim() ? [{ field_id: deviationField.trim(), status: deviationStatus }] : [] },
    ];
    if (await save("CALLER_PIPELINES", { pipelines: next }, pipelineSop, pipelineReason)) { setVersion(""); setPipelineReason(""); }
  }

  async function removePipeline(item: Pipeline) {
    const next = pipelines.filter((p) => p !== item);
    if (!next.length) { setMessage(t("policies.lastPipeline")); return; }
    const reason = window.prompt(t("policies.removeReasonPrompt"));
    if (!reason) return;
    await save("CALLER_PIPELINES", { pipelines: next }, callerPolicy?.sop_reference ?? "", reason);
  }

  const sopValid = (sop: string, reason: string) => sop.trim().length > 0 && reason.trim().length >= 10;

  return (
    <section className="panel settings-section policies-panel">
      <div className="panel-head"><h2>{t(`settings.tab.${group}` as never)}</h2></div>
      {message && <p className="notice" role="status" style={{ whiteSpace: "pre-line" }}>{message}</p>}
      <fieldset className="plain-fieldset" disabled={!ready}>

      <SettingBlock id="ranking" title={t("policies.ranking")} hidden={group !== "interpretation"} version={rankingPolicy?.version}>
      <p className="muted">{t("policies.rankingHelp")}</p>
      <p className="muted">{rankingPolicy ? `v${rankingPolicy.version} · ${rankingPolicy.sop_reference}` : t("policies.rankingDefault")}</p>
      <div className="m10-form-grid">
        <label>{t("policies.rankingMode")}<select value={rankingMode} disabled={!canEdit} onChange={(e) => setRankingMode(e.target.value)}>
          <option value="ALL_SPECIES">{t("policies.rankingAll")}</option>
          <option value="HUMAN_ONLY">{t("policies.rankingHuman")}</option>
        </select></label>
        {canEdit && <>
          <label>{t("policies.sop")}<input value={rankingSop} onChange={(e) => setRankingSop(e.target.value)} maxLength={200} placeholder="SOP-BIO-004" /></label>
          <label>{t("policies.reason")}<input value={rankingReason} onChange={(e) => setRankingReason(e.target.value)} maxLength={2000} /></label>
          <button type="button" className="primary" disabled={saving || !sopValid(rankingSop, rankingReason)}
            onClick={() => void save("PHENOTYPE_RANKING", { mode: rankingMode }, rankingSop, rankingReason).then((ok) => { if (ok) setRankingReason(""); })}>{t("policies.approveRanking")}</button>
        </>}
      </div>
      </SettingBlock>

      <SettingBlock id="cnv" title={t("policies.cnv")} hidden={group !== "interpretation"} version={cnvPolicy?.version}>
      <p className="muted">{t("policies.cnvHelp")}</p>
      <LaneSetting policy={cnvPolicy as never} canEdit={canEdit} saving={saving} sopValid={sopValid} placeholder="SOP-CNV-001" onSave={(value, sop, reason) => save("CNV_INTERPRETATION", value, sop, reason)} />
      </SettingBlock>

      <SettingBlock id="mito" title={t("policies.mito")} hidden={group !== "interpretation"} version={mitoPolicy?.version}>
      <p className="muted">{t("policies.mitoHelp")}</p>
      <LaneSetting policy={mitoPolicy as never} canEdit={canEdit} saving={saving} sopValid={sopValid} placeholder="SOP-MT-001" level onSave={(value, sop, reason) => save("MITOCHONDRIAL_INTERPRETATION", value, sop, reason)} />
      </SettingBlock>

      <SettingBlock id="genes" title={t("policies.genes")} hidden={group !== "interpretation"} version={genesPolicy?.version}>
      <p className="muted">{t("policies.genesHelp")}</p>
      <LaneSetting policy={genesPolicy as never} canEdit={canEdit} saving={saving} sopValid={sopValid} placeholder="SOP-SMN-001" onSave={(value, sop, reason) => save("GENE_COPY_INTERPRETATION", value, sop, reason)} />
      </SettingBlock>

      <SettingBlock id="repeats" title={t("policies.repeats")} hidden={group !== "interpretation"} version={repeatsPolicy?.version}>
      <p className="muted">{t("policies.repeatsHelp")}</p>
      <LaneSetting policy={repeatsPolicy as never} canEdit={canEdit} saving={saving} sopValid={sopValid} placeholder="SOP-STR-001" onSave={(value, sop, reason) => save("REPEAT_EXPANSION_INTERPRETATION", value, sop, reason)} />
      </SettingBlock>

      <SettingBlock id="rearrangements" title={t("policies.rearrangements")} hidden={group !== "interpretation"} version={rearrangementsPolicy?.version}>
      <p className="muted">{t("policies.rearrangementsHelp")}</p>
      <LaneSetting policy={rearrangementsPolicy as never} canEdit={canEdit} saving={saving} sopValid={sopValid} placeholder="SOP-SV-001" onSave={(value, sop, reason) => save("REARRANGEMENT_INTERPRETATION", value, sop, reason)} />
      </SettingBlock>

      <SettingBlock id="chromosomes" title={t("policies.chromosomes")} hidden={group !== "interpretation"} version={chromosomesPolicy?.version}>
      <p className="muted">{t("policies.chromosomesHelp")}</p>
      <LaneSetting policy={chromosomesPolicy as never} canEdit={canEdit} saving={saving} sopValid={sopValid} placeholder="SOP-CHR-001" onSave={(value, sop, reason) => save("CHROMOSOME_NUMBER_INTERPRETATION", value, sop, reason)} />
      </SettingBlock>

      <SettingBlock id="pgx" title={t("policies.pgx")} hidden={group !== "interpretation"} version={pgxPolicy?.version}>
      <p className="muted">{t("policies.pgxHelp")}</p>
      <LaneSetting policy={pgxPolicy as never} canEdit={canEdit} saving={saving} sopValid={sopValid} placeholder="SOP-PGX-001" onSave={(value, sop, reason) => save("PHARMACOGENOMIC_INTERPRETATION", value, sop, reason)} />
      </SettingBlock>

      <SettingBlock id="case-access" title={t("policies.caseAccess")} hidden={group !== "security"} version={accessPolicy?.version}>
      <p className="muted">{accessPolicy ? `v${accessPolicy.version} · ${accessPolicy.sop_reference}` : t("policies.caseAccessDefault")}</p>
      <div className="m10-form-grid">
        <label>{t("policies.caseAccessMode")}<select value={accessMode} disabled={!canEdit} onChange={(e) => setAccessMode(e.target.value)}>
          <option value="ASSIGNED_ONLY">{t("policies.caseAccessAssigned")}</option>
          <option value="ALL_MEMBERS_BY_ROLE">{t("policies.caseAccessAll")}</option>
        </select></label>
        {canEdit && <>
          <label>{t("policies.sop")}<input value={accessSop} onChange={(e) => setAccessSop(e.target.value)} maxLength={200} placeholder="SOP-QA-001" /></label>
          <label>{t("policies.reason")}<input value={accessReason} onChange={(e) => setAccessReason(e.target.value)} maxLength={2000} /></label>
          <button type="button" className="primary" disabled={saving || !sopValid(accessSop, accessReason)}
            onClick={() => void save("CASE_ACCESS", { mode: accessMode }, accessSop, accessReason).then((ok) => { if (ok) setAccessReason(""); })}>{t("policies.approveCaseAccess")}</button>
        </>}
      </div>
      </SettingBlock>

      <SettingBlock id="caller-pipelines" title={t("policies.callerPipelines")} hidden={group !== "files"} version={callerPolicy?.version}>
      {callerPolicy && <p className="muted">v{callerPolicy.version} · {callerPolicy.sop_reference} · {callerPolicy.approved_at ? new Date(callerPolicy.approved_at).toLocaleString(uiLocale()) : "—"}</p>}
      {pipelines.length ? <table className="sl-table"><thead><tr><th>{t("policies.callerProfile")}</th><th>{t("policies.callerVersion")}</th><th>{t("policies.acceptedDeviations")}</th>{canEdit && <th />}</tr></thead>
        <tbody>{pipelines.map((p) => <tr key={`${p.caller_profile_id}-${p.caller_version}`}>
          <td>{p.caller_profile_id}</td><td>{p.caller_version === "*" ? t("policies.anyVersion") : p.caller_version}</td>
          <td>{p.accepted_deviations.map((d) => `${d.field_id} · ${label(d.status)}`).join(", ") || "—"}</td>
          {canEdit && <td><button className="secondary small" type="button" disabled={saving} onClick={() => void removePipeline(p)}>{t("policies.remove")}</button></td>}
        </tr>)}</tbody></table> : <p className="muted">{t("policies.noPipelines")}</p>}
      {canEdit && <div className="m10-form-grid">
        <label>{t("policies.callerProfile")}<select value={profile} onChange={(e) => setProfile(e.target.value)}>{CALLER_PROFILES.map((p) => <option key={p} value={p}>{p}</option>)}</select></label>
        <label>{t("policies.callerVersion")}<input value={version} onChange={(e) => setVersion(e.target.value)} placeholder="4.2.4 / *" /></label>
        <label>{t("policies.deviationField")}<input value={deviationField} onChange={(e) => setDeviationField(e.target.value.toUpperCase())} placeholder="GP" /></label>
        <label>{t("policies.deviationStatus")}<select value={deviationStatus} onChange={(e) => setDeviationStatus(e.target.value)}>{DEVIATIONS.map((d) => <option key={d} value={d}>{label(d)}</option>)}</select></label>
        <label>{t("policies.sop")}<input value={pipelineSop} onChange={(e) => setPipelineSop(e.target.value)} maxLength={200} placeholder="SOP-BIO-012" /></label>
        <label>{t("policies.reason")}<input value={pipelineReason} onChange={(e) => setPipelineReason(e.target.value)} maxLength={2000} /></label>
        <button type="button" className="primary" disabled={saving || !sopValid(pipelineSop, pipelineReason)} onClick={() => void addPipeline()}>{t("policies.approvePipeline")}</button>
      </div>}
      </SettingBlock>

      <SettingBlock id="candidate-scope" title={t("policies.candidateScope")} hidden={group !== "interpretation"} version={scopePolicy?.version}>
      <p className="muted">{scopePolicy ? `v${scopePolicy.version} · ${scopePolicy.sop_reference}` : t("policies.defaultScope")}</p>
      <div className="m10-form-grid">
        <label>{t("policies.scopeMode")}<select value={scopeMode} disabled={!canEdit} onChange={(e) => setScopeMode(e.target.value)}>
          <option value="CLINICAL_CANDIDATES">{t("policies.scopeClinical")}</option>
          <option value="CLINICAL_CANDIDATES_AND_UTR">{t("policies.scopeUtr")}</option>
          <option value="ALL_VARIANTS">{t("policies.scopeAll")}</option>
        </select></label>
        <label>{t("policies.maxAf")}<input inputMode="decimal" value={scopeAf} disabled={!canEdit || scopeMode === "ALL_VARIANTS"} onChange={(e) => setScopeAf(e.target.value)} /></label>
        {canEdit && <>
          <label>{t("policies.sop")}<input value={scopeSop} onChange={(e) => setScopeSop(e.target.value)} maxLength={200} placeholder="SOP-INT-004" /></label>
          <label>{t("policies.reason")}<input value={scopeReason} onChange={(e) => setScopeReason(e.target.value)} maxLength={2000} /></label>
          <button type="button" className="primary" disabled={saving || !sopValid(scopeSop, scopeReason) || !(Number(scopeAf) > 0 && Number(scopeAf) <= 1)}
            onClick={() => void save("CANDIDATE_SCOPE", { mode: scopeMode, max_population_frequency: Number(scopeAf) }, scopeSop, scopeReason).then((ok) => { if (ok) setScopeReason(""); })}>{t("policies.approveScope")}</button>
        </>}
      </div>
      </SettingBlock>

      <SettingBlock id="read-viewer" title={t("policies.readViewer")} hidden={group !== "files"} version={active("READ_VIEWER")?.version}>
        <ReadViewerPolicy policy={active("READ_VIEWER")} canEdit={canEdit} saving={saving} save={save} />
      </SettingBlock>

      <SettingBlock id="sign-in-security" title={t("policies.signIn")} hidden={group !== "security"} version={active("SIGN_IN_SECURITY")?.version}>
        <SignInPolicy policy={active("SIGN_IN_SECURITY")} canEdit={canEdit} saving={saving} save={save} />
      </SettingBlock>

      <SettingBlock id="read-limits" title={t("policies.readLimits")} hidden={group !== "files"} version={active("READ_LIMITS")?.version}>
        <ReadLimitsPolicy policy={active("READ_LIMITS")} canEdit={canEdit} saving={saving} save={save} />
      </SettingBlock>

      <SettingBlock id="independence" title={t("policies.independence")} hidden={group !== "security"} version={independencePolicy?.version}>
      <p className="muted">{independencePolicy ? `v${independencePolicy.version} · ${independencePolicy.sop_reference}` : t("policies.independenceDefault")}</p>
      <div className="m10-form-grid">
        <label className="inline"><input type="checkbox" checked={independentApproval} disabled={!canEdit} onChange={(e) => setIndependentApproval(e.target.checked)} />{t("policies.independentApproval")}</label>
        <label className="inline"><input type="checkbox" checked={independentSignout} disabled={!canEdit} onChange={(e) => setIndependentSignout(e.target.checked)} />{t("policies.independentSignout")}</label>
        <span />
        {canEdit && <>
          <label>{t("policies.sop")}<input value={indepSop} onChange={(e) => setIndepSop(e.target.value)} maxLength={200} placeholder="SOP-QA-002" /></label>
          <label>{t("policies.reason")}<input value={indepReason} onChange={(e) => setIndepReason(e.target.value)} maxLength={2000} /></label>
          <button type="button" className="primary" disabled={saving || !sopValid(indepSop, indepReason)}
            onClick={() => void save("REVIEW_INDEPENDENCE", { classification_approval: independentApproval, report_signout: independentSignout }, indepSop, indepReason).then((ok) => { if (ok) setIndepReason(""); })}>{t("policies.approveIndependence")}</button>
        </>}
      </div>
      </SettingBlock>

      <SettingBlock id="disease-context" title={t("policies.diseaseContext")} hidden={group !== "interpretation"} version={diseasePolicy?.version}>
      <p className="muted">{diseasePolicy ? `v${diseasePolicy.version} · ${diseasePolicy.sop_reference}` : t("policies.diseaseContextDefault")}</p>
      <div className="m10-form-grid">
        <label>{t("policies.diseaseContextMode")}<select value={diseaseMode} disabled={!canEdit} onChange={(e) => setDiseaseMode(e.target.value)}>
          <option value="REQUIRE_CASE_DISEASE">{t("policies.diseaseRequire")}</option>
          <option value="ASSUME_SPECIFICATION_SCOPE_WHEN_CASE_HAS_NONE">{t("policies.diseaseAssume")}</option>
        </select></label>
        <span />
        <span />
        {canEdit && <>
          <label>{t("policies.sop")}<input value={diseaseSop} onChange={(e) => setDiseaseSop(e.target.value)} maxLength={200} placeholder="SOP-INT-006" /></label>
          <label>{t("policies.reason")}<input value={diseaseReason} onChange={(e) => setDiseaseReason(e.target.value)} maxLength={2000} /></label>
          <button type="button" className="primary" disabled={saving || !sopValid(diseaseSop, diseaseReason)}
            onClick={() => void save("CLINGEN_DISEASE_CONTEXT", { mode: diseaseMode }, diseaseSop, diseaseReason).then((ok) => { if (ok) setDiseaseReason(""); })}>{t("policies.approveDiseaseContext")}</button>
        </>}
      </div>
      </SettingBlock>

      <SettingBlock id="report-identity" title={t("policies.labIdentity")} hidden={group !== "reports"} version={identityPolicy?.version}>
      <p className="muted">{identityPolicy ? `v${identityPolicy.version} · ${identityPolicy.sop_reference}` : t("policies.labIdentityDefault")}</p>
      <div className="m10-form-grid">
        <label>{t("policies.labName")}<input value={labIdentity.laboratory_name ?? ""} disabled={!canEdit} onChange={identityField("laboratory_name")} maxLength={300} /></label>
        <label>{t("policies.labAddress")}<input value={labIdentity.address ?? ""} disabled={!canEdit} onChange={identityField("address")} maxLength={1000} /></label>
        <label>{t("policies.labContact")}<input value={labIdentity.contact ?? ""} disabled={!canEdit} onChange={identityField("contact")} maxLength={500} /></label>
        <label>{t("policies.labDirector")}<input value={labIdentity.director ?? ""} disabled={!canEdit} onChange={identityField("director")} maxLength={300} /></label>
        <label>{t("policies.labAccreditations")}<textarea rows={3} value={labIdentity.accreditations ?? ""} disabled={!canEdit} onChange={identityField("accreditations")} /></label>
        <span />
        <label>{t("policies.labMethodology")}<textarea rows={4} value={labIdentity.methodology_statement ?? ""} disabled={!canEdit} onChange={identityField("methodology_statement")} maxLength={4000} /></label>
        <label>{t("policies.labNegative")}<textarea rows={4} value={labIdentity.negative_result_statement ?? ""} disabled={!canEdit} onChange={identityField("negative_result_statement")} maxLength={4000} /></label>
        <span />
        {canEdit && <>
          <label>{t("policies.sop")}<input value={labSop} onChange={(e) => setLabSop(e.target.value)} maxLength={200} placeholder="SOP-REP-001" /></label>
          <label>{t("policies.reason")}<input value={labReason} onChange={(e) => setLabReason(e.target.value)} maxLength={2000} /></label>
          <button type="button" className="primary" disabled={saving || !(labIdentity.laboratory_name ?? "").trim() || !sopValid(labSop, labReason)}
            onClick={() => void save("REPORT_LABORATORY_IDENTITY", identityValue(), labSop, labReason).then((ok) => { if (ok) setLabReason(""); })}>{t("policies.approveLabIdentity")}</button>
        </>}
      </div>
      </SettingBlock>

      <SettingBlock id="lof-genes" title={t("policies.lofTitle")} hidden={group !== "interpretation"} version={lofPolicy?.version}>
      <p className="muted">{lofPolicy ? `v${lofPolicy.version} · ${lofPolicy.sop_reference} · ${(lofPolicy.value?.genes ?? []).length} ${t("policies.lofGenes")}` : t("policies.lofDefault")}</p>
      <GeneList approved={approvedLof} pending={lofGenes} canEdit={canEdit} onRemove={gene => setLofGenes(cur => (cur.length ? cur : approvedLof as typeof cur).filter(g => g.gene !== gene))} />
      {canEdit && <div className="m10-form-grid">
        <label>{t("policies.lofGene")}<input value={newLof.gene} onChange={(e) => setNewLof((v) => ({ ...v, gene: e.target.value.toUpperCase() }))} placeholder="ASXL1" /></label>
        <label>{t("policies.lofBasis")}<input value={newLof.basis} onChange={(e) => setNewLof((v) => ({ ...v, basis: e.target.value }))} /></label>
        <label>{t("policies.lofReference")}<input value={newLof.reference} onChange={(e) => setNewLof((v) => ({ ...v, reference: e.target.value }))} placeholder="https://" /></label>
        <button type="button" className="secondary" disabled={!canEdit || !newLof.gene.trim() || !newLof.basis.trim() || !newLof.reference.startsWith("https://")} onClick={addLofGene}>{t("policies.lofAdd")}</button>
        <p className="muted">{t("policies.lofClinGen")} <a href="https://ftp.clinicalgenome.org/ClinGen_gene_curation_list_GRCh38.tsv" target="_blank" rel="noreferrer">ClinGen_gene_curation_list_GRCh38.tsv</a>. {t("policies.lofClinGenHelp")}</p>
        <label className="inline"><input type="checkbox" checked={lofRecessive} onChange={(e) => setLofRecessive(e.target.checked)} />{t("policies.lofRecessive")}</label>
        <label>{t("policies.lofFile")}<input type="file" accept="application/json,.tsv,.txt" onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; void loadLofFile(file); }} /></label>
        <label>{t("policies.sop")}<input value={lofSop} onChange={(e) => setLofSop(e.target.value)} maxLength={200} placeholder="SOP-INT-003" /></label>
        <label>{t("policies.reason")}<input value={lofReason} onChange={(e) => setLofReason(e.target.value)} maxLength={2000} /></label>
        <button type="button" className="primary" disabled={saving || !lofGenes.length || !sopValid(lofSop, lofReason)}
          onClick={() => void save("LOF_DISEASE_MECHANISM", { genes: lofGenes }, lofSop, lofReason).then((ok) => { if (ok) { setLofReason(""); setLofGenes([]); } })}>{t("policies.approveLof")}</button>
      </div>}
      </SettingBlock>

      <SettingBlock id="gene-criteria-title" title={t("policies.geneCriteriaTitle")} hidden={group !== "interpretation"} version={geneCriteriaPolicy?.version}>
      <p className="muted">{geneCriteriaPolicy ? `v${geneCriteriaPolicy.version} · ${geneCriteriaPolicy.sop_reference} · ${(geneCriteriaPolicy.value?.genes ?? []).length} ${t("policies.lofGenes")}` : t("policies.geneCriteriaDefault")}</p>
      <GeneList approved={approvedCriteria} pending={geneCriteria} canEdit={canEdit} onRemove={gene => setGeneCriteria(cur => (cur.length ? cur : approvedCriteria).filter(g => g.gene !== gene))} />
      {canEdit && <div className="m10-form-grid">
        <GeneCriteriaForm onAdd={addGeneCriteria} />
        <label>{t("policies.geneCriteriaFile")}<input type="file" accept="application/json" onChange={(e) => void loadGeneCriteriaFile(e.target.files?.[0])} /></label>
        <label>{t("policies.sop")}<input value={geneSop} onChange={(e) => setGeneSop(e.target.value)} maxLength={200} placeholder="SOP-INT-004" /></label>
        <label>{t("policies.reason")}<input value={geneReason} onChange={(e) => setGeneReason(e.target.value)} maxLength={2000} /></label>
        <button type="button" className="primary" disabled={saving || !geneCriteria.length || !sopValid(geneSop, geneReason)}
          onClick={() => void save("GENE_LEVEL_CRITERIA", { genes: geneCriteria }, geneSop, geneReason).then((ok) => { if (ok) { setGeneReason(""); setGeneCriteria([]); } })}>{t("policies.approveGeneCriteria")}</button>
      </div>}
      </SettingBlock>

      </fieldset>
      {policies.length > 0 && group === "interpretation" && <details style={{ marginTop: 16 }}><summary>{t("policies.history")} ({policies.length})</summary>
        <div className="history-list">{policies.map((p) => <div className="history-row" key={p.policy_id}>
          <span>{p.approved_at ? new Date(p.approved_at).toLocaleString(uiLocale()) : "—"}</span>
          <strong>{POLICY_NAMES[p.policy_key] ? t(POLICY_NAMES[p.policy_key]) : label(p.policy_key)} v{p.version} · {label(p.status)}</strong>
          <p>{p.sop_reference} · {p.reason}</p>
        </div>)}</div>
      </details>}
    </section>
  );
}
