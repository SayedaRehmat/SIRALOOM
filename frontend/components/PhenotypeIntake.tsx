"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useLanguage } from "../lib/i18n";
import type { TranslationKey } from "../lib/messages";
import { uiLocale } from "../lib/locale";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;
type Props = { caseId: string; apiFetch: ApiFetch };
type PhenotypeRow = {
  phenotype_id: string;
  hpo_id: string;
  canonical_hpo_id?: string | null;
  label?: string | null;
  phenotype_status: string;
  subject_member_id?: string | null;
  observed_at?: string | null;
  onset?: string | null;
  severity?: string | null;
  clinical_attributes?: Record<string, any>;
  ontology_resolution?: Record<string, any>;
  source?: string;
  evidence?: Record<string, any>;
};
type Term = { hpo_id: string; label: string };
type Member = {
  id: string;
  member_identifier: string;
  relationship_to_proband?: string | null;
  is_proband?: boolean;
  affected_status?: string;
};

const STATUSES = ["PRESENT", "ABSENT", "EXCLUDED", "UNKNOWN", "NOT_ASSESSED"];
const AGE_UNITS = ["YEARS", "MONTHS", "WEEKS", "DAYS"];
const LATERALITY = ["UNKNOWN", "LEFT", "RIGHT", "BILATERAL", "UNILATERAL", "MIDLINE", "NOT_APPLICABLE"];
const TEMPORAL = ["UNKNOWN", "CONTINUOUS", "EPISODIC", "RECURRENT", "PROGRESSIVE", "REGRESSIVE", "STATIC"];

function toIso8601Duration(value: string, unit: string, t: (key: TranslationKey) => string): string {
  const numeric = value.trim();
  if (!/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(numeric) || !Number.isFinite(Number(numeric)) || Number(numeric) < 0) {
    throw new Error(t("phenotypeIntake.ageInvalid"));
  }
  const suffix: Record<string, string> = { YEARS: "Y", MONTHS: "M", WEEKS: "W", DAYS: "D" };
  const component = suffix[unit];
  if (!component) throw new Error(t("phenotypeIntake.ageUnitUnsupported"));
  return `P${numeric}${component}`;
}


/** The recorded details in words, one per line. */
function RecordFields({ value }: { value: Record<string, unknown> }) {
  const { label } = useLanguage();
  const say = (v: unknown): string => v && typeof v === "object" ? Object.values(v).map(say).filter(Boolean).join(" ") : typeof v === "string" && /^[A-Z_]+$/.test(v) ? label(v) : String(v ?? "");
  return <ul>{Object.entries(value).filter(([, v]) => v !== "UNKNOWN" && say(v)).map(([k, v]) => <li key={k}>{label(k)}: {say(v)}</li>)}</ul>;
}

export default function PhenotypeIntake({ caseId, apiFetch }: Props) {
  const { t, label: enumText } = useLanguage();
  const [rows, setRows] = useState<PhenotypeRow[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [termQuery, setTermQuery] = useState("");
  const [terms, setTerms] = useState<Term[]>([]);
  const [ontologyAvailability, setOntologyAvailability] = useState("CHECKING");
  const [hpoId, setHpoId] = useState("");
  const [label, setLabel] = useState("");
  const [status, setStatus] = useState("PRESENT");
  const [subjectMemberId, setSubjectMemberId] = useState("");
  const [observedAt, setObservedAt] = useState("");
  const [onset, setOnset] = useState("");
  const [severity, setSeverity] = useState("");
  const [ageValue, setAgeValue] = useState("");
  const [ageUnit, setAgeUnit] = useState("YEARS");
  const [resolutionAgeValue, setResolutionAgeValue] = useState("");
  const [resolutionAgeUnit, setResolutionAgeUnit] = useState("YEARS");
  const [severityHpoId, setSeverityHpoId] = useState("");
  const [laterality, setLaterality] = useState("UNKNOWN");
  const [temporalPattern, setTemporalPattern] = useState("UNKNOWN");
  const [courseHpoId, setCourseHpoId] = useState("");
  const [modifierIds, setModifierIds] = useState("");
  const [siteSystem, setSiteSystem] = useState("");
  const [siteCode, setSiteCode] = useState("");
  const [siteDisplay, setSiteDisplay] = useState("");
  const [episodeCount, setEpisodeCount] = useState("");
  const [episodePeriod, setEpisodePeriod] = useState("");
  const [episodeUnit, setEpisodeUnit] = useState("WEEKS");
  const [source, setSource] = useState("CLINICAL_INPUT");
  const [evidenceReference, setEvidenceReference] = useState("");
  const [clinicalNote, setClinicalNote] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    if (!caseId) return;
    setLoading(true);
    setError("");
    try {
      const [phenotypeResult, pedigreeResult] = await Promise.all([
        apiFetch(`/cases/${caseId}/phenotypes`),
        apiFetch(`/cases/${caseId}/pedigree`),
      ]);
      setRows(phenotypeResult.phenotypes ?? []);
      setMembers(pedigreeResult.members ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("phenotypeIntake.loadFailed"));
    } finally {
      setLoading(false);
    }
  }, [apiFetch, caseId]);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    const query = termQuery.trim();
    if (query.length < 2) {
      setTerms([]);
      setOntologyAvailability("NOT_CHECKED");
      return;
    }
    let cancelled = false;
    const handle = window.setTimeout(async () => {
      try {
        const result = await apiFetch(`/cases/${caseId}/phenotype-terms?q=${encodeURIComponent(query)}&limit=20`);
        if (cancelled) return;
        setOntologyAvailability(result.availability ?? "UNAVAILABLE");
        setTerms(result.terms ?? []);
      } catch {
        if (cancelled) return;
        setOntologyAvailability("UNAVAILABLE");
        setTerms([]);
      }
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(handle);
    };
  }, [apiFetch, caseId, termQuery]);

  const selectedMember = useMemo(
    () => members.find(member => member.id === subjectMemberId),
    [members, subjectMemberId],
  );

  const selectTerm = (term: Term) => {
    setHpoId(term.hpo_id);
    setLabel(term.label);
    setTermQuery(`${term.hpo_id} · ${term.label}`);
    setTerms([]);
  };

  const resetForm = () => {
    setHpoId("");
    setLabel("");
    setTermQuery("");
    setStatus("PRESENT");
    setObservedAt("");
    setOnset("");
    setSeverity("");
    setAgeValue("");
    setResolutionAgeValue("");
    setResolutionAgeUnit("YEARS");
    setSeverityHpoId("");
    setLaterality("UNKNOWN");
    setTemporalPattern("UNKNOWN");
    setCourseHpoId("");
    setModifierIds("");
    setSiteSystem("");
    setSiteCode("");
    setSiteDisplay("");
    setEpisodeCount("");
    setEpisodePeriod("");
    setEvidenceReference("");
    setClinicalNote("");
  };

  const remove = async (id: string) => {
    const reason = window.prompt(t("phenotypeIntake.removeReason"));
    if (reason === null) return;
    setError(""); setNotice("");
    if (!reason.trim()) { setError(t("phenotypeIntake.reasonNeeded")); return; }
    try {
      await apiFetch(`/cases/${caseId}/phenotypes/${id}/remove`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ reason: reason.trim() }) });
      setNoteAdded({}); await refresh(); setNotice(t("phenotypeIntake.removed"));
      window.dispatchEvent(new Event("siraloom-case"));
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
  };

  const [noteText, setNoteText] = useState("");
  const [noteSuggestions, setNoteSuggestions] = useState<Array<{ hpo_id: string; label: string; status: string; matched_text: string; sentence: string }>>([]);
  const [noteBusy, setNoteBusy] = useState(false);
  const [noteAdded, setNoteAdded] = useState<Record<string, boolean>>({});
  const suggestFromNote = async () => {
    setNoteBusy(true); setError(""); setNoteAdded({});
    try {
      const result = await apiFetch(`/cases/${caseId}/phenotype-suggestions`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note: noteText }) });
      setNoteSuggestions(result?.suggestions ?? []);
      if (result?.availability !== "AVAILABLE") setError(t("phenotypeIntake.noteUnavailable"));
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { setNoteBusy(false); }
  };
  const acceptSuggestion = async (item: { hpo_id: string; label: string; status: string; sentence: string }) => {
    try {
      await apiFetch(`/cases/${caseId}/phenotypes`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
        hpo_id: item.hpo_id, label: item.label, phenotype_status: item.status, source: "CLINICAL_NOTE",
        evidence: { clinical_note: item.sentence } }) });
      setNoteAdded(prev => ({ ...prev, [item.hpo_id]: true }));
      await refresh();
      window.dispatchEvent(new Event("siraloom-case"));
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
  };

  // What the order from the LIMS said. Received data is shown here until the laboratory records it.
  const [ordered, setOrdered] = useState<{ phenotypes: Array<{ hpo_id: string; label?: string }>; diagnoses: Array<{ code?: string; text?: string }> }>({ phenotypes: [], diagnoses: [] });
  useEffect(() => {
    if (!caseId) return;
    let stopped = false;
    apiFetch(`/cases/${caseId}`).then((data: any) => {
      if (!stopped) setOrdered({ phenotypes: data?.clinical_context?.order_phenotypes ?? [], diagnoses: data?.clinical_context?.order_diagnoses ?? [] });
    }).catch(() => undefined);
    return () => { stopped = true; };
  }, [caseId]); // eslint-disable-line react-hooks/exhaustive-deps
  const acceptOrdered = async (item: { hpo_id: string; label?: string }) => {
    try {
      await apiFetch(`/cases/${caseId}/phenotypes`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
        hpo_id: item.hpo_id, label: item.label || undefined, phenotype_status: "PRESENT", source: "TEST_ORDER" }) });
      await refresh();
      window.dispatchEvent(new Event("siraloom-case"));
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
  };

  const save = async () => {
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const clinicalAttributes: Record<string, any> = {
        laterality,
        temporal_pattern: temporalPattern,
      };
      if (ageValue.trim()) clinicalAttributes.onset_age_iso8601 = toIso8601Duration(ageValue, ageUnit, t);
      if (resolutionAgeValue.trim()) clinicalAttributes.resolution_age_iso8601 = toIso8601Duration(resolutionAgeValue, resolutionAgeUnit, t);
      if (severityHpoId.trim()) clinicalAttributes.severity_hpo_id = severityHpoId.trim();
      if (courseHpoId.trim()) clinicalAttributes.clinical_course_hpo_id = courseHpoId.trim();
      const modifiers = modifierIds.split(/[;,\s]+/).map(value => value.trim()).filter(Boolean);
      if (modifiers.length) clinicalAttributes.modifier_hpo_ids = modifiers;
      if (siteSystem.trim() || siteCode.trim() || siteDisplay.trim()) {
        clinicalAttributes.anatomical_site = {
          system: siteSystem.trim(),
          code: siteCode.trim(),
          display: siteDisplay.trim() || undefined,
        };
      }
      if (episodeCount.trim() || episodePeriod.trim()) {
        clinicalAttributes.episode_frequency = {
          count: Number(episodeCount),
          period_value: Number(episodePeriod),
          period_unit: episodeUnit,
        };
      }
      const evidence: Record<string, string> = {};
      if (evidenceReference.trim()) evidence.source_reference = evidenceReference.trim();
      if (clinicalNote.trim()) evidence.clinical_note = clinicalNote.trim();

      const saved = await apiFetch(`/cases/${caseId}/phenotypes`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          hpo_id: hpoId.trim(),
          label: label.trim() || undefined,
          phenotype_status: status,
          subject_member_id: subjectMemberId || undefined,
          observed_at: observedAt ? new Date(observedAt).toISOString() : undefined,
          onset: onset.trim() || undefined,
          severity: severity.trim() || undefined,
          clinical_attributes: clinicalAttributes,
          source,
          evidence,
        }),
      });
      await refresh();
      const resolution = saved?.ontology_resolution?.primary_term?.status ?? "UNKNOWN";
      setNotice(
        resolution === "CURRENT" || resolution === "ALTERNATE_ID"
          ? t("phenotypeIntake.saved")
          : t("phenotypeIntake.savedUnresolved"),
      );
      resetForm();
      window.dispatchEvent(new Event("siraloom-case"));
    } catch (err) {
      setError(err instanceof Error ? err.message : t("phenotypeIntake.saveFailed"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="panel" id="clinical-phenotype-intake">
      <div className="panel-head">
        <div>
          <div className="section-kicker">{t("phenotypeIntake.kicker")}</div>
          <h3>{t("phenotypeIntake.title")}</h3>
        </div>
      </div>

      {(error || notice) && <p className={`stay-visible ${error ? "danger-text" : "notice"}`} role={error ? "alert" : "status"}>{error || notice}</p>}

      {(ordered.phenotypes.length > 0 || ordered.diagnoses.length > 0) && <div className="clinical-card">
        <h4>{t("phenotypeIntake.orderSection")}</h4>
        <p className="muted"><small>{t("phenotypeIntake.orderHelp")}</small></p>
        <ul className="note-suggestions">{ordered.phenotypes.map(item => {
          // The same finding of a relative is not the patient's.
          const recorded = rows.some(row => row.hpo_id === item.hpo_id && (!row.subject_member_id || members.some(m => m.id === row.subject_member_id && m.is_proband)));
          return <li key={item.hpo_id}><strong>{item.label || item.hpo_id}</strong> <small>{item.hpo_id}</small>{" "}
            <button className="text-button" type="button" disabled={recorded} onClick={() => void acceptOrdered(item)}>{recorded ? t("phenotypeIntake.noteAdded") : t("phenotypeIntake.noteAccept")}</button></li>;
        })}</ul>
        {ordered.diagnoses.length > 0 && <p>{t("phenotypeIntake.orderDiagnoses")}: {ordered.diagnoses.map(d => [d.text, d.code].filter(Boolean).join(" · ")).join("; ")}</p>}
      </div>}

      <div className="clinical-card">
        <h4>{t("phenotypeIntake.noteSection")}</h4>
        <p className="muted"><small>{t("phenotypeIntake.noteHelp")}</small></p>
        <textarea rows={4} value={noteText} onChange={event => setNoteText(event.target.value)} maxLength={20000} aria-label={t("phenotypeIntake.noteSection")} />
        <button className="button secondary" type="button" disabled={noteBusy || noteText.trim().length < 3} onClick={() => void suggestFromNote()}>{t("phenotypeIntake.noteFind")}</button>
        {noteSuggestions.length > 0 && <ul className="note-suggestions">
          {noteSuggestions.map(item => (
            <li key={item.hpo_id}>
              <span className={`badge ${item.status === "PRESENT" ? "success" : item.status === "EXCLUDED" ? "neutral" : "danger"}`}>{enumText(item.status)}</span>
              {" "}<strong>{item.label}</strong> <small>{item.hpo_id}</small>
              <div><small className="muted">“{item.sentence}”</small></div>
              <button className="text-button" type="button" disabled={item.status === "CONFLICTING" || noteAdded[item.hpo_id]} onClick={() => void acceptSuggestion(item)}>
                {noteAdded[item.hpo_id] ? t("phenotypeIntake.noteAdded") : t("phenotypeIntake.noteAccept")}
              </button>
            </li>
          ))}
        </ul>}
      </div>

      <div className="clinical-card">
        <h4>{t("phenotypeIntake.termSection")}</h4>
        <div className="m10-form-grid">
          <label>{t("phenotypeIntake.termSearch")}
            <input value={termQuery} onChange={event => { setTermQuery(event.target.value); setHpoId(""); setLabel(""); }} placeholder={t("phenotypeIntake.termSearchPlaceholder")} />
          </label>
        {terms.length > 0 && (
          <div className="stack" style={{ gridColumn: "1 / -1" }} role="listbox" aria-label={t("phenotypeIntake.searchResults")}>
            {terms.map(term => (
              <button type="button" className="secondary" key={term.hpo_id} onClick={() => selectTerm(term)}>
                <strong>{term.hpo_id}</strong> · {term.label}
              </button>
            ))}
          </div>
        )}
          <label>{t("phenotypeIntake.hpoId")}
            <input value={hpoId} onChange={event => setHpoId(event.target.value.toUpperCase())} placeholder="HP:0000000" />
          </label>
          <label>{t("phenotypeIntake.termLabel")}
            <input value={label} onChange={event => setLabel(event.target.value)} maxLength={500} placeholder={t("phenotypeIntake.termLabelPlaceholder")} />
          </label>
          <label>{t("phenotypeIntake.subject")}
            <select value={subjectMemberId} onChange={event => setSubjectMemberId(event.target.value)}>
              <option value="">{t("phenotypeIntake.subjectProband")}</option>
              {members.map(member => <option key={member.id} value={member.id}>{member.member_identifier}{member.relationship_to_proband ? ` · ${enumText(member.relationship_to_proband)}` : ""}{member.is_proband ? ` · ${t("phenotypeIntake.proband")}` : ""}</option>)}
            </select>
          </label>
          <label>{t("phenotypeIntake.status")}
            <select value={status} onChange={event => setStatus(event.target.value)}>
              {STATUSES.map(value => <option key={value} value={value}>{enumText(value)}</option>)}
            </select>
          </label>
          <label>{t("phenotypeIntake.observedAt")}
            <input type="datetime-local" value={observedAt} onChange={event => setObservedAt(event.target.value)} />
          </label>
        </div>
        {ontologyAvailability === "UNAVAILABLE" && <p className="quiet">{t("phenotypeIntake.ontologyUnavailable")}</p>}
        {selectedMember && <p className="quiet">{t("phenotypeIntake.familyMemberSubject")}: {selectedMember.member_identifier}</p>}
      </div>

      <details className="clinical-card">
        <summary>{t("phenotypeIntake.moreDetail")}</summary>
        <h4>{t("phenotypeIntake.characterization")}</h4>
        <div className="m10-form-grid">
          <label>{t("phenotypeIntake.onsetDescription")}
            <input value={onset} onChange={event => setOnset(event.target.value)} maxLength={200} placeholder={t("phenotypeIntake.onsetPlaceholder")} />
          </label>
          <label>{t("phenotypeIntake.onsetAge")}
            <input type="number" min="0" step="any" value={ageValue} onChange={event => setAgeValue(event.target.value)} placeholder={t("phenotypeIntake.onsetAgePlaceholder")} />
          </label>
          <label>{t("phenotypeIntake.ageUnit")}
            <select value={ageUnit} onChange={event => setAgeUnit(event.target.value)}>{AGE_UNITS.map(unit => <option key={unit} value={unit}>{enumText(unit)}</option>)}</select>
          </label>
          <label>{t("phenotypeIntake.resolutionAge")}
            <input type="number" min="0" step="any" value={resolutionAgeValue} onChange={event => setResolutionAgeValue(event.target.value)} placeholder={t("phenotypeIntake.resolutionAgePlaceholder")} />
          </label>
          <label>{t("phenotypeIntake.resolutionAgeUnit")}
            <select value={resolutionAgeUnit} onChange={event => setResolutionAgeUnit(event.target.value)}>{AGE_UNITS.map(unit => <option key={unit} value={unit}>{enumText(unit)}</option>)}</select>
          </label>
          <label>{t("phenotypeIntake.severityWording")}
            <input value={severity} onChange={event => setSeverity(event.target.value)} maxLength={100} placeholder={t("phenotypeIntake.severityPlaceholder")} />
          </label>
          <label>{t("phenotypeIntake.severityHpo")}
            <input value={severityHpoId} onChange={event => setSeverityHpoId(event.target.value.toUpperCase())} placeholder={t("phenotypeIntake.hpoOptional")} />
          </label>
          <label>{t("phenotypeIntake.laterality")}
            <select value={laterality} onChange={event => setLaterality(event.target.value)}>{LATERALITY.map(value => <option key={value} value={value}>{enumText(value)}</option>)}</select>
          </label>
          <label>{t("phenotypeIntake.temporal")}
            <select value={temporalPattern} onChange={event => setTemporalPattern(event.target.value)}>{TEMPORAL.map(value => <option key={value} value={value}>{enumText(value)}</option>)}</select>
          </label>
          <label>{t("phenotypeIntake.courseHpo")}
            <input value={courseHpoId} onChange={event => setCourseHpoId(event.target.value.toUpperCase())} placeholder={t("phenotypeIntake.courseHpoPlaceholder")} />
          </label>
          <label>{t("phenotypeIntake.modifiers")}
            <input value={modifierIds} onChange={event => setModifierIds(event.target.value.toUpperCase())} placeholder={t("phenotypeIntake.modifiersPlaceholder")} />
          </label>
        </div>
        <h4>{t("phenotypeIntake.siteSection")}</h4>
        <div className="m10-form-grid">
          <label>{t("phenotypeIntake.siteSystem")}
            <input value={siteSystem} onChange={event => setSiteSystem(event.target.value)} placeholder={t("phenotypeIntake.siteSystemPlaceholder")} />
          </label>
          <label>{t("phenotypeIntake.siteCode")}
            <input value={siteCode} onChange={event => setSiteCode(event.target.value)} placeholder={t("phenotypeIntake.code")} />
          </label>
          <label>{t("phenotypeIntake.siteDisplay")}
            <input value={siteDisplay} onChange={event => setSiteDisplay(event.target.value)} placeholder={t("phenotypeIntake.siteDisplayPlaceholder")} />
          </label>
          <label>{t("phenotypeIntake.episodes")}
            <input type="number" min="1" step="1" value={episodeCount} onChange={event => setEpisodeCount(event.target.value)} placeholder={t("phenotypeIntake.count")} />
          </label>
          <label>{t("phenotypeIntake.periodValue")}
            <input type="number" min="0.001" step="any" value={episodePeriod} onChange={event => setEpisodePeriod(event.target.value)} placeholder={t("phenotypeIntake.period")} />
          </label>
          <label>{t("phenotypeIntake.periodUnit")}
            <select value={episodeUnit} onChange={event => setEpisodeUnit(event.target.value)}>{["HOURS", "DAYS", "WEEKS", "MONTHS", "YEARS"].map(unit => <option key={unit} value={unit}>{enumText(unit)}</option>)}</select>
          </label>
        </div>
      </details>

      <div className="clinical-card">
        <h4>{t("phenotypeIntake.provenance")}</h4>
        <div className="m10-form-grid">
          <label>{t("phenotypeIntake.source")}
            <select value={source} onChange={event => setSource(event.target.value)}>
              <option value="CLINICAL_INPUT">{enumText("CLINICAL_INPUT")}</option><option value="CLINICIAN_EXAMINATION">{enumText("CLINICIAN_EXAMINATION")}</option><option value="MEDICAL_RECORD">{enumText("MEDICAL_RECORD")}</option><option value="FAMILY_HISTORY">{enumText("FAMILY_HISTORY")}</option><option value="LABORATORY_REPORT">{enumText("LABORATORY_REPORT")}</option><option value="PATIENT_REPORTED">{enumText("PATIENT_REPORTED")}</option><option value="OTHER">{enumText("OTHER")}</option>
            </select>
          </label>
          <label>{t("phenotypeIntake.reference")}
            <input value={evidenceReference} onChange={event => setEvidenceReference(event.target.value)} maxLength={1000} placeholder={t("phenotypeIntake.referencePlaceholder")} />
          </label>
        </div>
        <label>{t("phenotypeIntake.note")}
          <textarea value={clinicalNote} onChange={event => setClinicalNote(event.target.value)} rows={3} maxLength={5000} placeholder={t("phenotypeIntake.notePlaceholder")} />
        </label>
        <div className="actions-row">
          <button type="button" className="primary" onClick={save} disabled={saving || !hpoId.trim()}>{saving ? t("phenotypeIntake.saving") : t("phenotypeIntake.save")}</button>
          <button type="button" className="secondary" onClick={resetForm} disabled={saving}>{t("phenotypeIntake.clear")}</button>
          <button type="button" className="secondary" onClick={() => void refresh()} disabled={loading}>{loading ? t("phenotypeIntake.refreshing") : t("phenotypeIntake.refresh")}</button>
        </div>
      </div>

      <div className="clinical-card">
        <h4>{t("phenotypeIntake.recorded")} ({rows.length})</h4>
        {loading ? <p className="quiet">{t("phenotypeIntake.loading")}</p> : rows.length === 0 ? <p className="quiet">{t("phenotypeIntake.none")}</p> : (
          <div className="stack">
            {rows.map(row => {
              const resolution = row.ontology_resolution?.primary_term?.status ?? "NOT_RECORDED";
              const member = members.find(item => item.id === row.subject_member_id);
              return (
                <article className="keyline" key={row.phenotype_id}>
                  <div>
                    <strong>{row.canonical_hpo_id || row.hpo_id} · {row.label || row.ontology_resolution?.primary_term?.label || t("phenotypeIntake.unresolvedTerm")}</strong>
                    <div>{enumText(row.phenotype_status)} · {member ? member.member_identifier : t("phenotypeIntake.subjectProband")}</div>
                    <small>{row.observed_at ? new Date(row.observed_at).toLocaleString(uiLocale()) : t("phenotypeIntake.observedAtMissing")}{row.onset ? ` · ${t("phenotypeIntake.onset")}: ${row.onset}` : ""}{row.severity ? ` · ${t("phenotypeIntake.severity")}: ${row.severity}` : ""}{row.clinical_attributes?.severity_hpo_id ? ` · ${t("phenotypeIntake.severityTerm")}: ${row.clinical_attributes.severity_hpo_id}` : ""}</small>
                    {resolution !== "CURRENT" && resolution !== "ALTERNATE_ID" && <small className="danger-text">{t("phenotypeIntake.needsReview")}</small>}
                    {Object.values(row.clinical_attributes ?? {}).some(v => v && v !== "UNKNOWN") && <details><summary>{t("phenotypeIntake.attributes")}</summary><RecordFields value={row.clinical_attributes ?? {}} /></details>}
                    {row.evidence && Object.keys(row.evidence).length > 0 && <details><summary>{t("phenotypeIntake.evidence")}</summary><RecordFields value={row.evidence} /></details>}
                  </div>
                  <button type="button" className="text-button" onClick={() => void remove(row.phenotype_id)}>{t("phenotypeIntake.remove")}</button>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
