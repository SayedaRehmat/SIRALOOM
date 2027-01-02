"use client";

import { useEffect, useState } from "react";
import { useLanguage } from "../lib/i18n";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;
const PATIENT = ["full_name", "date_of_birth", "sex", "medical_record_number"] as const;
const ORDER = ["ordering_clinician", "ordering_institution", "requisition_id"] as const;

/** Patient identification and test order: printed on the clinical report, which requires two identifiers. */
export default function PatientOrder({ caseId, apiFetch }: { caseId: string; apiFetch: ApiFetch }) {
  const { t, label } = useLanguage();
  const [context, setContext] = useState<Record<string, any>>({});
  const [patient, setPatient] = useState<Record<string, string>>({});
  const [order, setOrder] = useState<Record<string, string>>({});
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  const [loaded, setLoaded] = useState(false);   // typing before the saved values arrive would be overwritten by them

  useEffect(() => {
    let cancelled = false; setLoaded(false);
    apiFetch(`/cases/${caseId}`).then((data) => {
      if (cancelled) return;
      const ctx = data?.clinical_context ?? {};
      setContext(ctx); setPatient({ ...(ctx.patient ?? {}) }); setOrder({ ...(ctx.order ?? {}) }); setLoaded(true);
    }).catch((e) => setMessage(e instanceof Error ? e.message : String(e)));
    return () => { cancelled = true; };
  }, [caseId, apiFetch]);

  const identifiers = [patient.full_name, patient.date_of_birth, patient.medical_record_number].filter((v) => v && v.trim()).length;
  const save = async () => {
    setSaving(true); setMessage("");
    const clean = (o: Record<string, string>) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, (v ?? "").trim()]).filter(([, v]) => v));
    try {
      // The rest of the case may have changed, also by the form below on this page. Only another patient or order is a conflict.
      const now = (await apiFetch(`/cases/${caseId}`))?.clinical_context ?? {};
      const same = (part: "patient" | "order") => JSON.stringify(now[part] ?? {}) === JSON.stringify(context[part] ?? {});
      const before = same("patient") && same("order") ? now : context;
      const next = { ...before, patient: clean(patient), order: clean(order) };
      const data = await apiFetch(`/cases/${caseId}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ clinical_context: next, before_context: before }) });
      setContext(data?.clinical_context ?? next); setMessage(t("patient.saved"));
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); } finally { setSaving(false); }
  };

  return (
    <section className="panel patient-order">
      <div className="panel-head"><h3>{t("patient.title")}</h3>
        <span className={`badge ${identifiers >= 2 && order.ordering_clinician ? "success" : "danger"}`}>{identifiers >= 2 && order.ordering_clinician ? t("patient.complete") : t("patient.incomplete")}</span></div>
      <fieldset className="plain-fieldset" disabled={!loaded}><div className="patient-grid">
        <label>{t("patient.full_name")}<input value={patient.full_name ?? ""} onChange={(e) => setPatient({ ...patient, full_name: e.target.value })} autoComplete="off" /></label>
        <label>{t("patient.date_of_birth")}<input type="date" value={patient.date_of_birth ?? ""} onChange={(e) => setPatient({ ...patient, date_of_birth: e.target.value })} /></label>
        <label>{t("patient.sex")}<select value={patient.sex ?? ""} onChange={(e) => setPatient({ ...patient, sex: e.target.value })}>
          <option value="">—</option>{["FEMALE", "MALE", "UNKNOWN"].map((v) => <option key={v} value={v}>{label(v)}</option>)}</select></label>
        <label>{t("patient.medical_record_number")}<input value={patient.medical_record_number ?? ""} onChange={(e) => setPatient({ ...patient, medical_record_number: e.target.value })} autoComplete="off" /></label>
        <label>{t("patient.ordering_clinician")}<input value={order.ordering_clinician ?? ""} onChange={(e) => setOrder({ ...order, ordering_clinician: e.target.value })} /></label>
        <label>{t("patient.ordering_institution")}<input value={order.ordering_institution ?? ""} onChange={(e) => setOrder({ ...order, ordering_institution: e.target.value })} /></label>
        <label>{t("patient.requisition_id")}<input value={order.requisition_id ?? ""} onChange={(e) => setOrder({ ...order, requisition_id: e.target.value })} /></label>
      </div></fieldset>
      <div className="form-actions"><button type="button" className="primary" disabled={saving || !loaded} onClick={() => void save()}>{t("patient.save")}</button>{message && <span className="muted">{message}</span>}</div>
    </section>
  );
}
