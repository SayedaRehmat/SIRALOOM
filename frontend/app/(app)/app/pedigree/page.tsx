"use client";

import { RoleFence } from "../../../../components/role-fence";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { apiJson } from "../../../../lib/api-client";
import { openAnalysis } from "../../../../lib/open-analysis";
import { useLanguage } from "../../../../lib/i18n";

type Member = { id: string; member_identifier: string; relationship_to_proband: string; sex: string | null; affected_status: string; is_proband: boolean; sampled: boolean; specimen_id: string | null };
type GenotypeState = { parentage_doubtful?: boolean; status: "NOT_RUN" | "SUCCEEDED" | "FAILED" | "READING"; error?: string; at?: string; observations?: number; samples?: string[]; missing_samples?: string[]; merged_file?: boolean; not_examined?: number; scope?: string };
type Relationship = { id: string; parent_member_id: string; child_member_id: string };
type Specimen = { specimen_id: string; specimen_identifier: string; metadata?: Record<string, unknown> };
const RELATIONS = ["PROBAND", "MOTHER", "FATHER", "SIBLING", "BROTHER", "SISTER", "SON", "DAUGHTER", "MATERNAL_GRANDMOTHER", "MATERNAL_GRANDFATHER", "PATERNAL_GRANDMOTHER", "PATERNAL_GRANDFATHER", "AUNT", "UNCLE", "COUSIN", "OTHER"];
const SEX_OF: Record<string, string> = Object.fromEntries([...["MOTHER", "SISTER", "DAUGHTER", "MATERNAL_GRANDMOTHER", "PATERNAL_GRANDMOTHER", "AUNT"].map(r => [r, "FEMALE"]), ...["FATHER", "BROTHER", "SON", "MATERNAL_GRANDFATHER", "PATERNAL_GRANDFATHER", "UNCLE"].map(r => [r, "MALE"])]);
const EMPTY_MEMBER = { member_identifier: "", relationship_to_proband: "PROBAND", sex: "UNKNOWN", affected_status: "UNKNOWN", specimen_id: "" };

/** Standard pedigree symbols (Bennett et al., NSGC): square = male, circle = female, diamond = unknown; filled = affected; arrow = proband. */
export default function PedigreePage() {
  const { t, label, say } = useLanguage();
  const [members, setMembers] = useState<Member[]>([]);
  const [relationships, setRelationships] = useState<Relationship[]>([]);
  const [message, setMessage] = useState("");
  const [caseId, setCaseId] = useState("");
  const [specimens, setSpecimens] = useState<Specimen[]>([]);
  const [draft, setDraft] = useState(EMPTY_MEMBER);
  const [parentId, setParentId] = useState("");
  const [childId, setChildId] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState("");
  const [analysisId, setAnalysisId] = useState("");
  const [genotypes, setGenotypes] = useState<GenotypeState | null>(null);
  const load = useCallback(async (id: string) => {
    const [body, record] = await Promise.all([apiJson(`/cases/${id}/pedigree`), apiJson(`/cases/${id}`)]);
    setMembers(body.members ?? []); setRelationships(body.relationships ?? []); setSpecimens(record.specimens ?? []);
  }, []);
  useEffect(() => {
    const id = window.localStorage.getItem("siraloom.case_id") ?? "";
    if (!id) { setMessage(t("pedigree.noCase")); return; }
    setCaseId(id);
    openAnalysis().then(analysis => {
      setAnalysisId(analysis);
      if (analysis) apiJson(`/analyses/${analysis}/family-genotypes`).then(setGenotypes).catch(() => setGenotypes(null));
    }).catch(() => undefined);   // load() below says why
    load(id).catch(e => setMessage(e instanceof Error ? e.message : String(e)));
  }, [t, load]);

  // The relatives' genotypes are read from the family VCF by the server; wait for its answer.
  const readGenotypes = async () => {
    const before = genotypes?.at ?? "";
    setGenotypes({ status: "READING" }); setMessage("");
    try {
      await apiJson(`/analyses/${analysisId}/family-genotypes`, { method: "POST" });
      for (let i = 0; i < 100; i++) {
        await new Promise(r => setTimeout(r, 3000));
        const state: GenotypeState = await apiJson(`/analyses/${analysisId}/family-genotypes`);
        if (state.at && state.at !== before) { setGenotypes(state); return; }
      }
      setMessage(t("pedigree.genotypesSlow"));
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); }
    setGenotypes(await apiJson(`/analyses/${analysisId}/family-genotypes`).catch(() => null));
  };
  const edit = (m: Member) => {
    setEditing(m.id); setMessage("");
    setDraft({ member_identifier: m.member_identifier, relationship_to_proband: m.is_proband ? "PROBAND" : m.relationship_to_proband || "OTHER",
      sex: m.sex || "UNKNOWN", affected_status: m.affected_status, specimen_id: m.specimen_id ?? "" });
  };
  const remove = async (path: string, question: string) => {
    if (!window.confirm(question)) return;
    setBusy(true); setMessage("");
    try { await apiJson(`/cases/${caseId}/pedigree/${path}`, { method: "DELETE" }); setMessage(t("pedigree.removed")); await load(caseId); }
    catch (e) { setMessage(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };
  const nameOf = (id: string) => members.find(m => m.id === id)?.member_identifier ?? "";

  // Pre-analysis family entry: members (linked to their specimens) and parent-child links.
  const addMember = async (event: FormEvent) => {
    event.preventDefault(); if (!caseId || !draft.member_identifier.trim()) return;
    setBusy(true); setMessage("");
    try {
      await apiJson(`/cases/${caseId}/pedigree/members${editing ? `/${editing}` : ""}`, { method: editing ? "PUT" : "POST", body: JSON.stringify({
        member_identifier: draft.member_identifier.trim(), relationship_to_proband: draft.relationship_to_proband,
        sex: draft.sex, affected_status: draft.affected_status, is_proband: draft.relationship_to_proband === "PROBAND",
        sampled: Boolean(draft.specimen_id), specimen_id: draft.specimen_id || null }) });
      setDraft(EMPTY_MEMBER); setEditing(""); setMessage(t("pedigree.memberSaved")); await load(caseId);
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };
  const addRelationship = async (event: FormEvent) => {
    event.preventDefault(); if (!caseId || !parentId || !childId || parentId === childId) return;
    setBusy(true); setMessage("");
    try {
      await apiJson(`/cases/${caseId}/pedigree/relationships`, { method: "POST", body: JSON.stringify({ parent_member_id: parentId, child_member_id: childId }) });
      setParentId(""); setChildId(""); setMessage(t("pedigree.relationshipSaved")); await load(caseId);
    } catch (e) { setMessage(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };

  const layout = useMemo(() => {
    const parents = new Map<string, string[]>();
    relationships.forEach(r => parents.set(r.child_member_id, [...(parents.get(r.child_member_id) ?? []), r.parent_member_id]));
    const depth = new Map<string, number>();
    const level = (id: string, seen = new Set<string>()): number => {
      if (depth.has(id)) return depth.get(id)!;
      if (seen.has(id)) return 0;
      seen.add(id);
      const ps = parents.get(id) ?? [];
      const d = ps.length ? Math.max(...ps.map(p => level(p, seen))) + 1 : 0;
      depth.set(id, d); return d;
    };
    members.forEach(m => level(m.id));
    // A couple stands on one line, also when only one of them has recorded parents; children move down with them.
    for (let pass = 0, moved = true; moved && pass <= members.length; pass++) {
      moved = false;
      parents.forEach((ps, child) => {
        const row = Math.max(...ps.map(p => depth.get(p) ?? 0));
        ps.forEach(p => { if ((depth.get(p) ?? 0) < row) { depth.set(p, row); moved = true; } });
        if ((depth.get(child) ?? 0) < row + 1) { depth.set(child, row + 1); moved = true; }
      });
    }
    const rows = new Map<number, Member[]>();
    members.forEach(m => rows.set(depth.get(m.id) ?? 0, [...(rows.get(depth.get(m.id) ?? 0) ?? []), m]));
    const pos = new Map<string, { x: number; y: number }>();
    [...rows.entries()].forEach(([d, ms]) => ms.forEach((m, i) => pos.set(m.id, { x: 80 + i * 140, y: 60 + d * 130 })));
    const width = Math.max(320, ...[...rows.values()].map(ms => 80 + ms.length * 140));
    const height = 60 + (Math.max(0, ...rows.keys()) + 1) * 130;
    return { pos, width, height };
  }, [members, relationships]);

  const INK = "#3E2A20";
  const CLAY = "#94605A";
  const symbol = (m: Member, x: number, y: number) => {
    const fill = m.affected_status === "AFFECTED" ? INK : m.affected_status === "UNAFFECTED" ? "#fff" : "url(#unknown)";
    const sex = (m.sex ?? "").toUpperCase();
    if (sex === "MALE") return <rect x={x - 18} y={y - 18} width={36} height={36} fill={fill} stroke={INK} strokeWidth={1.6} />;
    if (sex === "FEMALE") return <circle cx={x} cy={y} r={19} fill={fill} stroke={INK} strokeWidth={1.6} />;
    return <polygon points={`${x},${y - 22} ${x + 22},${y} ${x},${y + 22} ${x - 22},${y}`} fill={fill} stroke={INK} strokeWidth={1.6} />;
  };

  // Couple lines and sibship lines (standard pedigree notation).
  const lines = useMemo(() => {
    const byChild = new Map<string, string[]>();
    relationships.forEach(r => byChild.set(r.child_member_id, [...(byChild.get(r.child_member_id) ?? []), r.parent_member_id]));
    const families = new Map<string, { parents: string[]; children: string[] }>();
    byChild.forEach((parents, child) => {
      const key = [...parents].sort().join("|");
      const family = families.get(key) ?? { parents: [...parents].sort(), children: [] };
      family.children.push(child);
      families.set(key, family);
    });
    const out: Array<{ x1: number; y1: number; x2: number; y2: number }> = [];
    families.forEach(({ parents, children }) => {
      const ps = parents.map(id => layout.pos.get(id)).filter(Boolean) as Array<{ x: number; y: number }>;
      const cs = children.map(id => layout.pos.get(id)).filter(Boolean) as Array<{ x: number; y: number }>;
      if (!ps.length || !cs.length) return;
      const py = ps[0].y;
      const minPx = Math.min(...ps.map(p => p.x)), maxPx = Math.max(...ps.map(p => p.x));
      if (ps.length > 1) out.push({ x1: minPx + 20, y1: py, x2: maxPx - 20, y2: py });
      const mid = (minPx + maxPx) / 2;
      const sibY = cs[0].y - 50;
      out.push({ x1: mid, y1: ps.length > 1 ? py : py + 58, x2: mid, y2: sibY });
      const minCx = Math.min(mid, ...cs.map(c => c.x)), maxCx = Math.max(mid, ...cs.map(c => c.x));
      out.push({ x1: minCx, y1: sibY, x2: maxCx, y2: sibY });
      cs.forEach(c => out.push({ x1: c.x, y1: sibY, x2: c.x, y2: c.y - 22 }));
    });
    return out;
  }, [relationships, layout]);

  return (
    <section className="page-stack">
      <header className="page-header"><h1>{t("pedigree.title")}</h1></header>
      {message && <p className="form-message" role="status">{message}</p>}
      {members.length ? <div className="pedigree-layout">
        <section className="panel pedigree-drawing">
          <svg role="img" aria-label={t("pedigree.title")} width={layout.width} height={layout.height} style={{ maxWidth: "100%" }}>
            <defs><pattern id="unknown" width="6" height="6" patternUnits="userSpaceOnUse"><path d="M0,6 L6,0" stroke="#A8968B" /></pattern>
              <marker id="arrow" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill={CLAY} /></marker></defs>
            {lines.map((l, i) => <line key={i} x1={l.x1} y1={l.y1} x2={l.x2} y2={l.y2} stroke={INK} strokeWidth={1.2} />)}
            {members.map(m => { const p = layout.pos.get(m.id)!; return <g key={m.id}>{symbol(m, p.x, p.y)}
              {m.is_proband && <path d={`M${p.x - 44},${p.y + 34} L${p.x - 24},${p.y + 16}`} stroke={CLAY} strokeWidth={2} markerEnd="url(#arrow)" />}
              {m.sampled && <text x={p.x + 24} y={p.y - 16} fontSize={13} fill={CLAY}>✓</text>}
              <text x={p.x} y={p.y + 40} textAnchor="middle" fontSize={12} fill={INK}>{m.member_identifier}</text>
              <text x={p.x} y={p.y + 54} textAnchor="middle" fontSize={10} fill="#80695E">{label(m.relationship_to_proband)}</text></g>; })}
          </svg>
          <p className="pedigree-legend">{t("pedigree.legend")}</p>
        </section>
        <section className="panel">
          <RoleFence quiet><div className="table-scroll"><table className="sl-table">
            <thead><tr><th>{t("pedigree.colMember")}</th><th>{t("pedigree.colRelationship")}</th><th>{t("pedigree.colSex")}</th><th>{t("pedigree.colStatus")}</th><th>{t("pedigree.colSampled")}</th><th /></tr></thead>
            <tbody>{members.map(m => <tr key={m.id}><td><strong>{m.member_identifier}</strong>{m.is_proband && <span className="badge active" style={{ marginInlineStart: 8 }}>{t("pedigree.proband")}</span>}</td><td>{label(m.relationship_to_proband)}</td><td>{m.sex ? label(m.sex) : "—"}</td><td>{label(m.affected_status)}</td><td>{m.sampled ? "✓" : "—"}</td><td><button className="ghost" type="button" disabled={busy} onClick={() => edit(m)}>{t("pedigree.edit")}</button> <button className="ghost danger-text" type="button" disabled={busy} onClick={() => void remove(`members/${m.id}`, `${t("pedigree.removeQuestion")} ${m.member_identifier}`)}>{t("pedigree.remove")}</button></td></tr>)}</tbody>
          </table></div>
          {relationships.length > 0 && <ul className="pedigree-links">{relationships.map(r => <li key={r.id}>{nameOf(r.parent_member_id)} → {nameOf(r.child_member_id)} <button className="ghost danger-text" type="button" disabled={busy} onClick={() => void remove(`relationships/${r.id}`, `${t("pedigree.removeQuestion")} ${nameOf(r.parent_member_id)} → ${nameOf(r.child_member_id)}`)}>{t("pedigree.remove")}</button></li>)}</ul>}
          {members.some(m => !m.is_proband && m.specimen_id) && <div className="family-genotypes">
            <h2>{t("pedigree.genotypes")}</h2>
            {genotypes?.parentage_doubtful && <p className="notice error-notice" role="alert">{t("triage.parentsDoNotFit")}</p>}
            <p className="muted">{t("pedigree.genotypesHelp")}</p>
            {!analysisId ? <p>{t("triage.noAnalysis")}</p> : <>
              {genotypes?.status === "SUCCEEDED" && <p role="status">{t("pedigree.genotypesRead")}: {(genotypes.samples ?? []).join(", ")} · {genotypes.observations}{genotypes.scope === "CANDIDATE_VARIANTS" ? ` · ${t("pedigree.genotypesCandidates")}` : ""}</p>}
              {!!genotypes?.missing_samples?.length && <p className="form-message" role="alert">{t("pedigree.genotypesMissing")}: {genotypes.missing_samples.join(", ")}</p>}
              {genotypes?.merged_file && <p className="form-message" role="alert">{t("pedigree.genotypesMerged")}{genotypes.not_examined ? ` ${t("pedigree.genotypesNotExamined")}: ${genotypes.not_examined}.` : ""}</p>}
              {genotypes?.status === "FAILED" && <p className="form-message" role="alert">{say(genotypes.error)}</p>}
              {genotypes?.status === "NOT_RUN" && <p>{t("pedigree.genotypesNotRun")}</p>}
              <button className="secondary" type="button" disabled={genotypes?.status === "READING"} onClick={() => void readGenotypes()}>{genotypes?.status === "READING" ? t("pedigree.genotypesReading") : t("pedigree.genotypesReadButton")}</button>
            </>}
          </div>}</RoleFence>
        </section>
      </div> : <section className="panel empty">
        <strong>{t("pedigree.none")}</strong>
        <p className="muted">{t("pedigree.recordHelp")}</p>
      </section>}
      {caseId && <RoleFence><section className="panel pedigree-entry">
        <h2>{t("pedigree.recordFamily")}</h2>
        <form className="pedigree-form" onSubmit={addMember}>
          <label>{t("pedigree.colMember")}<input required value={draft.member_identifier} onChange={e => setDraft(d => ({ ...d, member_identifier: e.target.value }))} placeholder="FATHER-01" /></label>
          <label>{t("pedigree.colRelationship")}<select value={draft.relationship_to_proband} onChange={e => setDraft(d => ({ ...d, relationship_to_proband: e.target.value, sex: SEX_OF[e.target.value] ?? d.sex }))}>{RELATIONS.map(r => <option key={r} value={r}>{label(r)}</option>)}</select></label>
          <label>{t("pedigree.colSex")}<select value={draft.sex} onChange={e => setDraft(d => ({ ...d, sex: e.target.value }))}>{["FEMALE", "MALE", "UNKNOWN"].map(v => <option key={v} value={v}>{label(v)}</option>)}</select></label>
          <label>{t("pedigree.colStatus")}<select value={draft.affected_status} onChange={e => setDraft(d => ({ ...d, affected_status: e.target.value }))}>{["AFFECTED", "UNAFFECTED", "UNKNOWN"].map(v => <option key={v} value={v}>{label(v)}</option>)}</select></label>
          <label>{t("pedigree.specimen")}<select value={draft.specimen_id} onChange={e => setDraft(d => ({ ...d, specimen_id: e.target.value }))}><option value="">{t("pedigree.notSampled")}</option>{specimens.map(sp => <option key={sp.specimen_id} value={sp.specimen_id}>{sp.specimen_identifier}{sp.metadata?.vcf_sample_name ? ` · ${String(sp.metadata.vcf_sample_name)}` : ""}</option>)}</select></label>
          <button className="primary" type="submit" disabled={busy || !draft.member_identifier.trim()}>{editing ? t("pedigree.saveMember") : t("pedigree.addMember")}</button>
          {editing && <button className="secondary" type="button" onClick={() => { setEditing(""); setDraft(EMPTY_MEMBER); }}>{t("pedigree.cancelEdit")}</button>}
        </form>
        {members.length > 1 && <form className="pedigree-form" onSubmit={addRelationship}>
          <label>{t("pedigree.parent")}<select value={parentId} onChange={e => setParentId(e.target.value)}><option value="">—</option>{members.map(m => <option key={m.id} value={m.id}>{m.member_identifier}</option>)}</select></label>
          <label>{t("pedigree.child")}<select value={childId} onChange={e => setChildId(e.target.value)}><option value="">—</option>{members.map(m => <option key={m.id} value={m.id}>{m.member_identifier}</option>)}</select></label>
          <button className="secondary" type="submit" disabled={busy || !parentId || !childId || parentId === childId}>{t("pedigree.addRelationship")}</button>
        </form>}
      </section></RoleFence>}
    </section>
  );
}
