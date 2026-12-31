"use client";

import { useCallback, useEffect, useState } from "react";
import { useLanguage } from "../lib/i18n";
import { uiLocale } from "../lib/locale";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;
type Props = { caseId: string; apiFetch: ApiFetch };
type PriorTest = {
  test_type: string;
  performed_at: string;
  laboratory: string;
  accession_reference: string;
  result_status: string;
  result_summary: string;
  source_reference: string;
  artifact_id: string;
};
type Differential = {
  system: string;
  code: string;
  display: string;
  certainty: string;
  clinical_status: string;
};
type Revision = {
  revision_id: string;
  version: number;
  intake_status: string;
  phenotype_review_status: string;
  family_history_review_status: string;
  phenotype_review_note: string | null;
  family_history_review_note: string | null;
  completion_note: string | null;
  context: Record<string, any>;
  recorded_at: string;
  recorded_by: string;
  recorded_by_name?: string | null;
};

const REVIEW_STATES = ["PENDING", "COMPLETE", "NOT_ASSESSED", "NOT_APPLICABLE"];
const RESULT_STATES = ["UNKNOWN", "POSITIVE", "NEGATIVE", "INCONCLUSIVE", "PENDING", "NOT_AVAILABLE"];
const CERTAINTY = ["CONSIDERED", "SUSPECTED", "CONFIRMED", "RULED_OUT", "UNKNOWN"];
const CLINICAL_STATUS = ["ACTIVE", "RULED_OUT", "RESOLVED", "UNKNOWN"];

const emptyPriorTest = (): PriorTest => ({
  test_type: "",
  performed_at: "",
  laboratory: "",
  accession_reference: "",
  result_status: "UNKNOWN",
  result_summary: "",
  source_reference: "",
  artifact_id: "",
});
const emptyDifferential = (): Differential => ({
  system: "http://snomed.info/sct",
  code: "",
  display: "",
  certainty: "CONSIDERED",
  clinical_status: "ACTIVE",
});

export default function ClinicalContextIntake({ caseId, apiFetch }: Props) {
  const { t, label } = useLanguage();
  const [latest, setLatest] = useState<Revision | null>(null);
  const [history, setHistory] = useState<Revision[]>([]);
  const [referralIndication, setReferralIndication] = useState("");
  const [referralQuestion, setReferralQuestion] = useState("");
  const [clinicalSummary, setClinicalSummary] = useState("");
  const [ageValue, setAgeValue] = useState("");
  const [ageUnit, setAgeUnit] = useState("YEARS");
  const [ageAsOfDate, setAgeAsOfDate] = useState("");
  const [priorTests, setPriorTests] = useState<PriorTest[]>([]);
  const [differentials, setDifferentials] = useState<Differential[]>([]);
  const [sourceReferences, setSourceReferences] = useState("");
  const [phenotypeReviewStatus, setPhenotypeReviewStatus] = useState("PENDING");
  const [familyReviewStatus, setFamilyReviewStatus] = useState("PENDING");
  const [phenotypeReviewNote, setPhenotypeReviewNote] = useState("");
  const [familyReviewNote, setFamilyReviewNote] = useState("");
  const [completionNote, setCompletionNote] = useState("");
  const [loading, setLoading] = useState(false);
  const [loaded, setLoaded] = useState(false);   // typing before the saved values arrive would be overwritten by them
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const applyRevision = useCallback((revision: Revision | null, legacy: Record<string, any> = {}) => {
    setLatest(revision);
    const context = revision?.context ?? {};
    setReferralIndication(context.referral_indication ?? legacy.indication ?? "");
    setReferralQuestion(context.referral_question ?? "");
    setClinicalSummary(context.clinical_summary ?? "");
    setAgeValue(context.age_at_assessment?.value?.toString() ?? "");
    setAgeUnit(context.age_at_assessment?.unit ?? "YEARS");
    setAgeAsOfDate(context.age_at_assessment?.as_of_date ?? "");
    setPriorTests((context.prior_testing ?? []).map((item: any) => ({
      test_type: item.test_type ?? "",
      performed_at: item.performed_at ?? "",
      laboratory: item.laboratory ?? "",
      accession_reference: item.accession_reference ?? "",
      result_status: item.result_status ?? "UNKNOWN",
      result_summary: item.result_summary ?? "",
      source_reference: item.source_reference ?? "",
      artifact_id: item.artifact_id ?? "",
    })));
    setDifferentials((context.differential_diagnoses ?? []).map((item: any) => ({
      system: item.system ?? "http://snomed.info/sct",
      code: item.code ?? "",
      display: item.display ?? "",
      certainty: item.certainty ?? "CONSIDERED",
      clinical_status: item.clinical_status ?? "ACTIVE",
    })));
    setSourceReferences((context.source_document_references ?? []).join("\n"));
    setPhenotypeReviewStatus(revision?.phenotype_review_status ?? "PENDING");
    setFamilyReviewStatus(revision?.family_history_review_status ?? "PENDING");
    setPhenotypeReviewNote(revision?.phenotype_review_note ?? "");
    setFamilyReviewNote(revision?.family_history_review_note ?? "");
    setCompletionNote(revision?.completion_note ?? "");
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await apiFetch(`/cases/${caseId}/clinical-intake`);
      setHistory(result.revisions ?? []);
      applyRevision(result.latest ?? null, result.legacy_clinical_context ?? {});
    } catch (err) {
      setError(err instanceof Error ? err.message : t("clinicalIntake.loadFailed"));
    } finally {
      setLoading(false); setLoaded(true);
    }
  }, [apiFetch, caseId, applyRevision]);

  useEffect(() => { void refresh(); }, [refresh]);

  const updatePriorTest = (index: number, key: keyof PriorTest, value: string) => {
    setPriorTests(current => current.map((item, i) => i === index ? { ...item, [key]: value } : item));
  };
  const updateDifferential = (index: number, key: keyof Differential, value: string) => {
    setDifferentials(current => current.map((item, i) => i === index ? { ...item, [key]: value } : item));
  };

  const save = async (intakeStatus: "DRAFT" | "COMPLETE" | "NOT_APPLICABLE") => {
    setError("");
    setNotice("");
    // Said here in the words of the page; a test without a name was left out without a word.
    if (ageValue.trim() && !ageAsOfDate) { setError(t("clinicalIntake.ageDateNeeded")); return; }
    if (priorTests.some(item => !item.test_type.trim() && [item.performed_at, item.laboratory, item.accession_reference, item.result_summary, item.source_reference, item.artifact_id].some(v => v.trim()))) { setError(t("clinicalIntake.testNameNeeded")); return; }
    if (differentials.some(item => item.code.trim() && !item.display.trim())) { setError(t("clinicalIntake.diagnosisNameNeeded")); return; }
    setSaving(true);
    try {
      const priorTesting = priorTests
        .filter(item => item.test_type.trim())
        .map(item => ({
          test_type: item.test_type.trim(),
          performed_at: item.performed_at || undefined,
          laboratory: item.laboratory.trim() || undefined,
          accession_reference: item.accession_reference.trim() || undefined,
          result_status: item.result_status,
          result_summary: item.result_summary.trim() || undefined,
          source_reference: item.source_reference.trim() || undefined,
          artifact_id: item.artifact_id.trim() || undefined,
        }));
      const differentialDiagnoses = differentials
        .filter(item => item.code.trim() || item.display.trim())
        .map(item => ({
          system: item.system.trim(),
          code: item.code.trim(),
          display: item.display.trim(),
          certainty: item.certainty,
          clinical_status: item.clinical_status,
        }));
      const payload = {
        intake_status: intakeStatus,
        referral_indication: referralIndication.trim() || undefined,
        referral_question: referralQuestion.trim() || undefined,
        clinical_summary: clinicalSummary.trim() || undefined,
        age_at_assessment: ageValue.trim() ? {
          value: Number(ageValue),
          unit: ageUnit,
          as_of_date: ageAsOfDate || undefined,
        } : undefined,
        prior_testing: priorTesting,
        differential_diagnoses: differentialDiagnoses,
        source_document_references: sourceReferences.split(/[;\n]/).map(item => item.trim()).filter(Boolean),
        phenotype_review_status: phenotypeReviewStatus,
        family_history_review_status: familyReviewStatus,
        phenotype_review_note: phenotypeReviewNote.trim() || undefined,
        family_history_review_note: familyReviewNote.trim() || undefined,
        completion_note: completionNote.trim() || undefined,
      };
      const result = await apiFetch(`/cases/${caseId}/clinical-intake/revisions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      await refresh();
      setNotice(`${t("clinicalIntake.revision")} v${result.version} · ${label(result.intake_status)} · ${t("clinicalIntake.savedNotice")}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : t("clinicalIntake.saveFailed"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="panel" id="clinical-context-intake">
      <div className="panel-head">
        <div>
          <div className="section-kicker">{t("clinicalIntake.kicker")}</div>
          <h3>{t("clinicalIntake.title")}</h3>
        </div>
        <span className="badge neutral">
          {latest ? `${t("clinicalIntake.revision")} v${latest.version} · ${label(latest.intake_status)}` : t("clinicalIntake.noRevision")}
        </span>
      </div>

      {error && <p className="danger-text" role="alert">{error}</p>}
      {notice && <p className="notice" role="status">{notice}</p>}

      <fieldset className="plain-fieldset" disabled={!loaded}>
      <div className="clinical-card">
        <h4>{t("clinicalIntake.referralContext")}</h4>
        <div className="m10-form-grid">
          <label>{t("clinicalIntake.indication")}
            <textarea rows={2} maxLength={2000} value={referralIndication} onChange={event => setReferralIndication(event.target.value)} placeholder={t("clinicalIntake.indicationPlaceholder")} />
          </label>
          <label>{t("clinicalIntake.question")}
            <textarea rows={2} maxLength={5000} value={referralQuestion} onChange={event => setReferralQuestion(event.target.value)} placeholder={t("clinicalIntake.questionPlaceholder")} />
          </label>
          <label>{t("clinicalIntake.summary")}
            <textarea rows={4} maxLength={15000} value={clinicalSummary} onChange={event => setClinicalSummary(event.target.value)} placeholder={t("clinicalIntake.summaryPlaceholder")} />
          </label>
        </div>
        <h4>{t("clinicalIntake.ageSection")}</h4>
        <div className="m10-form-grid">
          <label>{t("clinicalIntake.ageValue")}
            <input type="number" min="0" step="any" value={ageValue} onChange={event => setAgeValue(event.target.value)} placeholder={t("clinicalIntake.agePlaceholder")} />
          </label>
          <label>{t("clinicalIntake.ageUnit")}
            <select value={ageUnit} onChange={event => setAgeUnit(event.target.value)}>{["YEARS", "MONTHS", "WEEKS", "DAYS"].map(unit => <option key={unit} value={unit}>{label(unit)}</option>)}</select>
          </label>
          <label>{t("clinicalIntake.ageAsOf")}
            <input type="date" value={ageAsOfDate} onChange={event => setAgeAsOfDate(event.target.value)} />
          </label>
        </div>
      </div>

      <details className="clinical-card" open={priorTests.length > 0 || undefined}>
        <summary>{t("clinicalIntake.priorTesting")} ({priorTests.length})</summary>
        <div className="panel-head">
          <button type="button" className="secondary" onClick={() => setPriorTests(current => [...current, emptyPriorTest()])}>{t("clinicalIntake.addPriorTest")}</button>
        </div>
        {priorTests.map((item, index) => (
          <div className="clinical-card" key={index}>
            <div className="m10-form-grid">
              <label>{t("clinicalIntake.testType")}
                <input value={item.test_type} onChange={event => updatePriorTest(index, "test_type", event.target.value)} placeholder={t("clinicalIntake.testPlaceholder")} />
              </label>
              <label>{t("clinicalIntake.performedOn")}
                <input type="date" value={item.performed_at} onChange={event => updatePriorTest(index, "performed_at", event.target.value)} />
              </label>
              <label>{t("clinicalIntake.laboratory")}
                <input value={item.laboratory} onChange={event => updatePriorTest(index, "laboratory", event.target.value)} />
              </label>
              <label>{t("clinicalIntake.accession")}
                <input value={item.accession_reference} onChange={event => updatePriorTest(index, "accession_reference", event.target.value)} />
              </label>
              <label>{t("clinicalIntake.resultStatus")}
                <select value={item.result_status} onChange={event => updatePriorTest(index, "result_status", event.target.value)}>{RESULT_STATES.map(value => <option key={value} value={value}>{label(value)}</option>)}</select>
              </label>
              <label>{t("clinicalIntake.artifactId")}
                <input value={item.artifact_id} onChange={event => updatePriorTest(index, "artifact_id", event.target.value)} placeholder={t("clinicalIntake.artifactPlaceholder")} />
              </label>
              <label>{t("clinicalIntake.sourceReference")}
                <input value={item.source_reference} onChange={event => updatePriorTest(index, "source_reference", event.target.value)} placeholder={t("clinicalIntake.sourceReferencePlaceholder")} />
              </label>
              <label>{t("clinicalIntake.resultSummary")}
                <textarea rows={2} value={item.result_summary} onChange={event => updatePriorTest(index, "result_summary", event.target.value)} placeholder={t("clinicalIntake.resultSummaryPlaceholder")} />
              </label>
            </div>
            <button type="button" className="secondary" onClick={() => setPriorTests(current => current.filter((_, i) => i !== index))}>{t("clinicalIntake.removeTest")}</button>
          </div>
        ))}
        {priorTests.length === 0 && <p className="quiet">{t("clinicalIntake.noPriorTests")}</p>}
      </details>

      <details className="clinical-card" open={differentials.length > 0 || undefined}>
        <summary>{t("clinicalIntake.differentials")} ({differentials.length})</summary>
        <div className="panel-head">
          <button type="button" className="secondary" onClick={() => setDifferentials(current => [...current, emptyDifferential()])}>{t("clinicalIntake.addDifferential")}</button>
        </div>
        {differentials.map((item, index) => (
          <div className="m10-form-grid" key={index}>
            <label>{t("clinicalIntake.system")}
              <input value={item.system} onChange={event => updateDifferential(index, "system", event.target.value)} placeholder={t("clinicalIntake.systemPlaceholder")} />
            </label>
            <label>{t("clinicalIntake.code")}
              <input value={item.code} onChange={event => updateDifferential(index, "code", event.target.value)} />
            </label>
            <label>{t("clinicalIntake.display")}
              <input value={item.display} onChange={event => updateDifferential(index, "display", event.target.value)} />
            </label>
            <label>{t("clinicalIntake.certainty")}
              <select value={item.certainty} onChange={event => updateDifferential(index, "certainty", event.target.value)}>{CERTAINTY.map(value => <option key={value} value={value}>{label(value)}</option>)}</select>
            </label>
            <label>{t("clinicalIntake.clinicalStatus")}
              <select value={item.clinical_status} onChange={event => updateDifferential(index, "clinical_status", event.target.value)}>{CLINICAL_STATUS.map(value => <option key={value} value={value}>{label(value)}</option>)}</select>
            </label>
            <button type="button" className="secondary" onClick={() => setDifferentials(current => current.filter((_, i) => i !== index))}>{t("clinicalIntake.removeDifferential")}</button>
          </div>
        ))}
        {differentials.length === 0 && <p className="quiet">{t("clinicalIntake.noDifferentials")}</p>}
      </details>

      <div className="clinical-card">
        <h4>{t("clinicalIntake.attestations")}</h4>
        <div className="m10-form-grid">
          <label>{t("clinicalIntake.phenotypeReviewStatus")}
            <select value={phenotypeReviewStatus} onChange={event => setPhenotypeReviewStatus(event.target.value)}>{REVIEW_STATES.map(value => <option key={value} value={value}>{label(value)}</option>)}</select>
          </label>
          <label>{t("clinicalIntake.familyReviewStatus")}
            <select value={familyReviewStatus} onChange={event => setFamilyReviewStatus(event.target.value)}>{REVIEW_STATES.map(value => <option key={value} value={value}>{label(value)}</option>)}</select>
          </label>
          <label>{t("clinicalIntake.phenotypeNote")}
            <textarea rows={2} maxLength={5000} value={phenotypeReviewNote} onChange={event => setPhenotypeReviewNote(event.target.value)} placeholder={t("clinicalIntake.phenotypeNotePlaceholder")} />
          </label>
          <label>{t("clinicalIntake.familyNote")}
            <textarea rows={2} maxLength={5000} value={familyReviewNote} onChange={event => setFamilyReviewNote(event.target.value)} placeholder={t("clinicalIntake.familyNotePlaceholder")} />
          </label>
          <label>{t("clinicalIntake.notApplicableReason")}
            <textarea rows={2} maxLength={5000} value={completionNote} onChange={event => setCompletionNote(event.target.value)} placeholder={t("clinicalIntake.notApplicablePlaceholder")} />
          </label>
          <label>{t("clinicalIntake.sourceDocs")}
            <textarea rows={2} value={sourceReferences} onChange={event => setSourceReferences(event.target.value)} placeholder={t("clinicalIntake.sourceDocsPlaceholder")} />
          </label>
        </div>
        <div className="actions-row">
          <button type="button" className="secondary" onClick={() => void save("DRAFT")} disabled={saving}>{saving ? t("clinicalIntake.saving") : t("clinicalIntake.saveDraft")}</button>
          <button type="button" className="primary" onClick={() => void save("COMPLETE")} disabled={saving}>{t("clinicalIntake.complete")}</button>
          <button type="button" className="secondary" onClick={() => void save("NOT_APPLICABLE")} disabled={saving}>{t("clinicalIntake.markNotApplicable")}</button>
          <button type="button" className="secondary" onClick={() => void refresh()} disabled={loading}>{loading ? t("clinicalIntake.refreshing") : t("clinicalIntake.refresh")}</button>
        </div>
      </div>

      </fieldset>
      <details className="clinical-card">
        <summary>{t("clinicalIntake.history")} ({history.length})</summary>
        {history.length === 0 ? <p className="quiet">{t("clinicalIntake.noHistory")}</p> : (
          <div className="stack">
            {history.map(revision => (
              <article className="keyline" key={revision.revision_id}>
                <div>
                  <strong>{t("clinicalIntake.revision")} v{revision.version} · {label(revision.intake_status)}</strong>
                  <div>{t("clinicalIntake.phenotypeReview")}: {label(revision.phenotype_review_status)} · {t("clinicalIntake.familyReview")}: {label(revision.family_history_review_status)}</div>
                  <small>{new Date(revision.recorded_at).toLocaleString(uiLocale())} · {t("clinicalIntake.recordedBy")} {revision.recorded_by_name ?? revision.recorded_by}</small>
                  {revision.context?.referral_indication && <p>{revision.context.referral_indication}</p>}
                </div>
              </article>
            ))}
          </div>
        )}
      </details>
    </section>
  );
}
