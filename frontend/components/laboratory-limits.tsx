"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useLanguage } from "../lib/i18n";
import { uiLocale } from "../lib/locale";

type ApiFetch = (path: string, init?: RequestInit) => Promise<any>;

export type Limit = {
  key: string; name: string; kind: string; standard: string; default: number; value: number;
  set_by_the_laboratory: boolean; validation: string; measured_on: string; set_in: string; settable_here: boolean;
  whole_number: boolean; low: number | null; high: number | null; the_laboratory_must_establish_it: boolean;
  where_else: string; how_to_set_it: string;
};

const GROUP: Record<string, string> = {
  cnv: "limits.groupCnv", mito: "limits.groupMito", chromosome: "limits.groupChromosome",
  identity: "limits.groupIdentity", gene_copies: "limits.groupGeneCopies", repeats: "limits.groupRepeats",
  rearrangement: "limits.groupRearrangement", snv: "limits.groupSnv",
};

/** Every number that decides something about a patient, in one place: who chose it, and on what evidence. */
export function LaboratoryLimits({ apiFetch, canEdit }: { apiFetch: ApiFetch; canEdit: boolean }) {
  const { t } = useLanguage();
  const [limits, setLimits] = useState<Limit[]>([]);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [validation, setValidation] = useState<Record<string, string>>({});
  const [sop, setSop] = useState("");
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    try {
      const answer = await apiFetch("/api/v1/laboratory-limits");
      setLimits(answer.limits ?? []);
    } catch (e) { setMessage(e instanceof Error ? e.message : t("limits.loadFailed")); }
  }, [apiFetch, t]);
  useEffect(() => { void load(); }, [load]);

  const shown = (limit: Limit) => draft[limit.key] ?? String(limit.value);
  const number = (limit: Limit) => Number(shown(limit));
  const changed = useMemo(
    () => limits.filter(l => l.settable_here && draft[l.key] !== undefined && Number(draft[l.key]) !== l.value),
    [limits, draft]);
  const outOfRange = (limit: Limit) => {
    const value = number(limit);
    if (!Number.isFinite(value)) return true;
    if (limit.whole_number && !Number.isInteger(value)) return true;
    return (limit.low !== null && value < limit.low) || (limit.high !== null && value > limit.high);
  };
  const ready = changed.length > 0 && !changed.some(outOfRange)
    && changed.every(l => (validation[l.key] ?? "").trim().length >= 10)
    && sop.trim() !== "" && reason.trim().length >= 10;

  const save = async () => {
    setSaving(true); setMessage("");
    try {
      const value = {
        limits: Object.fromEntries([
          ...limits.filter(l => l.set_by_the_laboratory && !changed.some(c => c.key === l.key))
            .map(l => [l.key, { value: l.value, validation: l.validation }]),
          ...changed.map(l => [l.key, { value: number(l), validation: (validation[l.key] ?? "").trim() }]),
        ]),
      };
      await apiFetch("/api/v1/laboratory-policies/LABORATORY_LIMITS", {
        method: "PUT", body: JSON.stringify({ value, sop_reference: sop.trim(), reason: reason.trim() }),
      });
      setDraft({}); setValidation({}); setReason("");
      setMessage(t("limits.saved"));
      await load();
    } catch (e) { setMessage(e instanceof Error ? e.message : t("limits.saveFailed")); }
    finally { setSaving(false); }
  };

  const groups = useMemo(() => {
    const byGroup = new Map<string, Limit[]>();
    for (const limit of limits) {
      const name = GROUP[limit.key.split(".")[0]] ?? "limits.groupOther";
      byGroup.set(name, [...(byGroup.get(name) ?? []), limit]);
    }
    return [...byGroup.entries()];
  }, [limits]);

  const row = (limit: Limit) => {
    const locale = uiLocale();
    const standard = !limit.the_laboratory_must_establish_it;
    return <tr key={limit.key}>
      <td><strong>{limit.name}</strong><br /><code className="small">{limit.key}</code></td>
      <td>
        {limit.settable_here && canEdit
          ? <label className="small">
              <input inputMode="decimal" value={shown(limit)} aria-label={limit.name}
                     aria-invalid={outOfRange(limit) || undefined}
                     onChange={e => setDraft({ ...draft, [limit.key]: e.target.value })} />
              <span className="muted">{limit.low} – {limit.high}</span>
            </label>
          : <span>{limit.value.toLocaleString(locale)}</span>}
        {limit.value !== limit.default &&
          <><br /><span className="small muted">{t("limits.defaultWas")} {limit.default.toLocaleString(locale)}</span></>}
      </td>
      <td className="small">
        {standard
          ? <><strong>{t("limits.fixedByStandard")}</strong><br />{limit.standard}</>
          : <>{limit.set_by_the_laboratory
                ? <><strong>{t("limits.setByLaboratory")}</strong><br />{limit.validation}</>
                : <><strong>{t("limits.programDefault")}</strong><br />{limit.measured_on || limit.standard}</>}
             {limit.where_else && <><br /><em>{t("limits.setElsewhere")} {limit.how_to_set_it}</em></>}</>}
      </td>
      {canEdit && <td>
        {limit.settable_here && draft[limit.key] !== undefined && Number(draft[limit.key]) !== limit.value
          ? <label className="small">{t("limits.validation")}
              <textarea rows={2} maxLength={2000} value={validation[limit.key] ?? ""}
                        onChange={e => setValidation({ ...validation, [limit.key]: e.target.value })} />
            </label>
          : limit.settable_here ? <span className="muted small">—</span>
          : <span className="muted small">{t("limits.notHere")}</span>}
      </td>}
    </tr>;
  };

  return <section className="panel settings-section">
    <h2>{t("limits.title")}</h2>
    <p className="muted">{t("limits.intro")}</p>
    <p className="notice">{t("limits.defaultIsNotAValidation")}</p>
    {message && <p className="notice" role="status">{message}</p>}
    {groups.map(([name, rows]) => <details key={name} open>
      <summary>{t(name as never)}</summary>
      <table className="data-table">
        <thead><tr>
          <th>{t("limits.whatItDecides")}</th><th>{t("limits.value")}</th><th>{t("limits.whoChoseIt")}</th>
          {canEdit && <th>{t("limits.validation")}</th>}
        </tr></thead>
        <tbody>{rows.map(row)}</tbody>
      </table>
    </details>)}
    {canEdit && <div className="m10-form-grid">
      <label>{t("policies.sop")}
        <input value={sop} onChange={e => setSop(e.target.value)} maxLength={200} placeholder="SOP-INT-010" /></label>
      <label>{t("policies.reason")}
        <input value={reason} onChange={e => setReason(e.target.value)} maxLength={2000} /></label>
      <button type="button" className="primary" disabled={saving || !ready} onClick={() => void save()}>
        {t("limits.approve").replace("{count}", String(changed.length))}
      </button>
    </div>}
  </section>;
}
