"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useLanguage } from "../lib/i18n";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;

export type Study = {
  study_id: string; lane: string; title: string; document_id: string; status: string;
  conclusion: { verdict?: string; reasons?: string[] };
  supersedes_id: string | null; created_at: string | null;
  approved_by: string | null; approved_at: string | null; sop_reference: string; reason: string;
};

const LANE_NAME: Record<string, string> = {
  SNV_INDEL_INTERPRETATION: "validation.laneSnv", CNV_INTERPRETATION: "validation.laneCnv",
  MITOCHONDRIAL_INTERPRETATION: "validation.laneMito", GENE_COPY_INTERPRETATION: "validation.laneGeneCopies",
  REPEAT_EXPANSION_INTERPRETATION: "validation.laneRepeats", REARRANGEMENT_INTERPRETATION: "validation.laneRearrangements",
  CHROMOSOME_NUMBER_INTERPRETATION: "validation.laneChromosomes", PHARMACOGENOMIC_INTERPRETATION: "validation.laneMedicines",
};

type Row = Record<string, string>;
const MATERIAL: Row = { name: "", version: "", source: "", regions: "", samples: "1", note: "" };
const AGREEMENT: Row = { variant_type: "", expected: "", found: "", wrong_genotype: "0", extra: "0" };
const REPEAT: Row = { kind: "BETWEEN_RUNS", compared: "", same: "" };
const LEVEL: Row = { level: "", tested: "", detected: "" };

const lines = (text: string) => text.split("\n").map(one => one.trim()).filter(Boolean);
const whole = (value: string) => Math.trunc(Number(value) || 0);

/** The evidence behind each analysis: what was measured, what it showed, and the director's signature. */
export function ValidationStudies({ apiFetch, canApprove, canWrite }:
  { apiFetch: ApiFetch; canApprove: boolean; canWrite: boolean }) {
  const { t } = useLanguage();
  const [studies, setStudies] = useState<Study[]>([]);
  const [lanes, setLanes] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<string | null>(null);     // the study whose approval control is open
  const [sop, setSop] = useState("");
  const [reason, setReason] = useState("");
  const [writing, setWriting] = useState(false);

  // One new study, as the laboratory types it.
  const [lane, setLane] = useState("CNV_INTERPRETATION");
  const [title, setTitle] = useState("");
  const [documentId, setDocumentId] = useState("");
  const [intendedUse, setIntendedUse] = useState("");
  const [notFor, setNotFor] = useState("");
  const [deviations, setDeviations] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [author, setAuthor] = useState("");
  const [version, setVersion] = useState("");
  const [build, setBuild] = useState("GRCh38");
  const [caller, setCaller] = useState("");
  const [comparison, setComparison] = useState("");
  const [materials, setMaterials] = useState<Row[]>([{ ...MATERIAL }]);
  const [agreements, setAgreements] = useState<Row[]>([{ ...AGREEMENT }]);
  const [repeats, setRepeats] = useState<Row[]>([]);
  const [levels, setLevels] = useState<Row[]>([]);

  const load = useCallback(async () => {
    try {
      const answer = await apiFetch("/api/v1/validation-studies");
      setStudies(answer.studies ?? []);
      setLanes(answer.lanes ?? []);
    } catch (e) { setMessage(e instanceof Error ? e.message : t("validation.loadFailed")); }
  }, [apiFetch, t]);
  useEffect(() => { void load(); }, [load]);

  const openReport = async (study: Study) => {
    try {
      const page = await apiFetch(`/api/v1/validation-studies/${study.study_id}/report`);
      const url = URL.createObjectURL(new Blob([String(page)], { type: "text/html" }));
      window.open(url, "_blank", "noopener");
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) { setMessage(e instanceof Error ? e.message : t("validation.reportFailed")); }
  };

  const act = async (study: Study, what: "approve" | "withdraw") => {
    setBusy(true); setMessage("");
    try {
      await apiFetch(`/api/v1/validation-studies/${study.study_id}/${what}`, {
        method: "POST",
        body: JSON.stringify(what === "approve"
          ? { sop_reference: sop.trim(), reason: reason.trim() } : { reason: reason.trim() }),
      });
      setOpen(null); setSop(""); setReason("");
      setMessage(t(what === "approve" ? "validation.approved" : "validation.withdrawn"));
      await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : t("validation.saveFailed")); }
    finally { setBusy(false); }
  };

  const readyToWrite = title.trim().length >= 5 && intendedUse.trim().length >= 20
    && materials.some(m => m.name.trim()) && agreements.some(a => a.variant_type.trim());

  const write = async () => {
    setBusy(true); setMessage("");
    try {
      const study = {
        laboratory: "", lane, title: title.trim(), document_id: documentId.trim(),
        intended_use: intendedUse.trim(), not_validated_for: lines(notFor),
        method: {
          siraloom_version: version.trim(), lane, reference_build: build.trim(), caller: caller.trim(),
          knowledge_sources: {}, limits: {}, comparison: comparison.trim(),
        },
        materials: materials.filter(m => m.name.trim()).map(m => ({
          name: m.name.trim(), version: m.version.trim(), source: m.source.trim(), regions: m.regions.trim(),
          samples: whole(m.samples), note: m.note.trim(),
        })),
        agreements: agreements.filter(a => a.variant_type.trim()).map(a => ({
          variant_type: a.variant_type.trim(), expected: whole(a.expected), found: whole(a.found),
          wrong_genotype: whole(a.wrong_genotype), extra: whole(a.extra),
        })),
        repeats: repeats.filter(r => r.compared).map(r => ({
          kind: r.kind, compared: whole(r.compared), same: whole(r.same),
        })),
        detection: levels.filter(l => l.level).map(l => ({
          level: Number(l.level), tested: whole(l.tested), detected: whole(l.detected),
        })),
        deviations: lines(deviations), confirmation_policy: confirmation.trim(), author: author.trim(),
      };
      await apiFetch("/api/v1/validation-studies", {
        method: "POST",
        body: JSON.stringify({ lane, title: title.trim(), document_id: documentId.trim(), study }),
      });
      setWriting(false); setTitle(""); setDocumentId(""); setIntendedUse(""); setNotFor(""); setDeviations("");
      setConfirmation(""); setAuthor(""); setVersion(""); setCaller(""); setComparison("");
      setMaterials([{ ...MATERIAL }]); setAgreements([{ ...AGREEMENT }]); setRepeats([]); setLevels([]);
      setMessage(t("validation.written"));
      await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : t("validation.saveFailed")); }
    finally { setBusy(false); }
  };

  const byLane = useMemo(() => {
    const groups = new Map<string, Study[]>();
    for (const study of studies) groups.set(study.lane, [...(groups.get(study.lane) ?? []), study]);
    return [...groups.entries()];
  }, [studies]);

  const rowsEditor = (what: string, rows: Row[], set: (rows: Row[]) => void, blank: Row, labels: string[]) =>
    <fieldset className="small">
      <legend>{what}</legend>
      {rows.map((row, index) => <div className="m10-form-grid" key={index}>
        {Object.keys(blank).map((field, place) =>
          <label key={field}>{labels[place]}
            <input value={row[field]} aria-label={`${what} ${labels[place]}`}
                   onChange={e => set(rows.map((one, i) => i === index ? { ...one, [field]: e.target.value } : one))} />
          </label>)}
        <button type="button" onClick={() => set(rows.filter((_one, i) => i !== index))}>{t("validation.removeRow")}</button>
      </div>)}
      <button type="button" onClick={() => set([...rows, { ...blank }])}>{t("validation.addRow")}</button>
    </fieldset>;

  return <section className="panel settings-section">
    <h2>{t("validation.title")}</h2>
    <p className="muted">{t("validation.intro")}</p>
    <p className="notice">{t("validation.softwareDoesNotDecide")}</p>
    {message && <p className="notice" role="status">{message}</p>}

    {studies.length === 0 && <p className="muted">{t("validation.none")}</p>}
    {byLane.map(([laneKey, rows]) => <details key={laneKey} open>
      <summary>{t((LANE_NAME[laneKey] ?? "validation.laneOther") as never)}</summary>
      <table className="data-table">
        <thead><tr>
          <th>{t("validation.study")}</th><th>{t("validation.status")}</th><th>{t("validation.whatItConcluded")}</th>
          <th>{t("validation.document")}</th>
        </tr></thead>
        <tbody>{rows.map(study => <tr key={study.study_id}>
          <td><strong>{study.title}</strong>{study.document_id && <><br /><code className="small">{study.document_id}</code></>}
            {study.supersedes_id && <><br /><span className="small muted">{t("validation.replacesAnother")}</span></>}</td>
          <td className="small">{t(`validation.status${study.status}` as never)}
            {study.approved_at && <><br /><span className="muted">{study.approved_at.slice(0, 10)}</span></>}
            {study.sop_reference && <><br /><span className="muted">{study.sop_reference}</span></>}</td>
          <td className="small">{study.conclusion?.verdict ?? "—"}
            {(study.conclusion?.reasons ?? []).length > 0 &&
              <ul>{(study.conclusion.reasons ?? []).map((why, i) => <li key={i}>{why}</li>)}</ul>}</td>
          <td className="small">
            <button type="button" onClick={() => void openReport(study)}>{t("validation.openReport")}</button>
            {canApprove && study.status === "DRAFT" && <>
              <br /><button type="button" onClick={() => { setOpen(open === study.study_id ? null : study.study_id); setSop(""); setReason(""); }}>
                {t("validation.approveThis")}</button></>}
            {open === study.study_id && <div className="m10-form-grid">
              <label>{t("policies.sop")}
                <input value={sop} onChange={e => setSop(e.target.value)} maxLength={200} placeholder="SOP-VAL-004" /></label>
              <label>{t("policies.reason")}
                <textarea rows={2} maxLength={2000} value={reason} onChange={e => setReason(e.target.value)} /></label>
              <button type="button" className="primary" disabled={busy || !sop.trim() || reason.trim().length < 10}
                      onClick={() => void act(study, "approve")}>{t("validation.sign")}</button>
              <button type="button" disabled={busy || reason.trim().length < 10}
                      onClick={() => void act(study, "withdraw")}>{t("validation.withdraw")}</button>
            </div>}
          </td>
        </tr>)}</tbody>
      </table>
    </details>)}

    {canWrite && <>
      <button type="button" onClick={() => setWriting(!writing)}>{t("validation.writeNew")}</button>
      {writing && <div className="settings-section">
        <div className="m10-form-grid">
          <label>{t("validation.analysis")}
            <select value={lane} onChange={e => setLane(e.target.value)}>
              {lanes.map(one => <option key={one} value={one}>{t((LANE_NAME[one] ?? "validation.laneOther") as never)}</option>)}
            </select></label>
          <label>{t("validation.studyTitle")}
            <input value={title} onChange={e => setTitle(e.target.value)} maxLength={300} /></label>
          <label>{t("validation.document")}
            <input value={documentId} onChange={e => setDocumentId(e.target.value)} maxLength={200} placeholder="VAL-CNV-001" /></label>
          <label>{t("validation.author")}
            <input value={author} onChange={e => setAuthor(e.target.value)} maxLength={200} /></label>
          <label>{t("validation.siraloomVersion")}
            <input value={version} onChange={e => setVersion(e.target.value)} maxLength={100} /></label>
          <label>{t("validation.caller")}
            <input value={caller} onChange={e => setCaller(e.target.value)} maxLength={200} /></label>
          <label>{t("validation.build")}
            <input value={build} onChange={e => setBuild(e.target.value)} maxLength={50} /></label>
        </div>
        <label>{t("validation.intendedUse")}
          <textarea rows={3} maxLength={2000} value={intendedUse} onChange={e => setIntendedUse(e.target.value)} /></label>
        <label>{t("validation.notValidatedFor")}
          <textarea rows={2} maxLength={2000} value={notFor} onChange={e => setNotFor(e.target.value)} /></label>
        <label>{t("validation.comparison")}
          <textarea rows={2} maxLength={1000} value={comparison} onChange={e => setComparison(e.target.value)} /></label>
        {rowsEditor(t("validation.materials"), materials, setMaterials, MATERIAL,
          [t("validation.material"), t("validation.version"), t("validation.source"), t("validation.regions"),
           t("validation.samples"), t("validation.note")])}
        {rowsEditor(t("validation.agreements"), agreements, setAgreements, AGREEMENT,
          [t("validation.variantType"), t("validation.expected"), t("validation.found"),
           t("validation.wrongGenotype"), t("validation.extra")])}
        {rowsEditor(t("validation.repeats"), repeats, setRepeats, REPEAT,
          [t("validation.repeatKind"), t("validation.compared"), t("validation.same")])}
        {rowsEditor(t("validation.detection"), levels, setLevels, LEVEL,
          [t("validation.level"), t("validation.replicates"), t("validation.detected")])}
        <label>{t("validation.deviations")}
          <textarea rows={2} maxLength={2000} value={deviations} onChange={e => setDeviations(e.target.value)} /></label>
        <label>{t("validation.confirmationPolicy")}
          <textarea rows={2} maxLength={1000} value={confirmation} onChange={e => setConfirmation(e.target.value)} /></label>
        <button type="button" className="primary" disabled={busy || !readyToWrite} onClick={() => void write()}>
          {t("validation.saveDraft")}</button>
        <p className="small muted">{t("validation.draftIsNotApproved")}</p>
      </div>}
    </>}
  </section>;
}
