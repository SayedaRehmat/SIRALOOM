"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { apiJson } from "../../../../lib/api-client";
import { useLanguage } from "../../../../lib/i18n";

type Member = { id: string; member_identifier: string; relationship_to_proband: string; sex: string | null; affected_status: string; is_proband: boolean; sampled: boolean };
type Relationship = { parent_member_id: string; child_member_id: string };

/** Standard pedigree symbols (Bennett et al., NSGC): square = male, circle = female, diamond = unknown; filled = affected; arrow = proband. */
export default function PedigreePage() {
  const { t, label } = useLanguage();
  const [members, setMembers] = useState<Member[]>([]);
  const [relationships, setRelationships] = useState<Relationship[]>([]);
  const [message, setMessage] = useState("");
  useEffect(() => {
    const caseId = window.localStorage.getItem("siraloom.case_id") ?? "";
    if (!caseId) { setMessage(t("pedigree.noCase")); return; }
    apiJson(`/cases/${caseId}/pedigree`).then(body => { setMembers(body.members ?? []); setRelationships(body.relationships ?? []); })
      .catch(e => setMessage(e instanceof Error ? e.message : String(e)));
  }, [t]);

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
      out.push({ x1: mid, y1: ps.length > 1 ? py : py + 20, x2: mid, y2: sibY });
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
          <table className="sl-table">
            <thead><tr><th>{t("pedigree.colMember")}</th><th>{t("pedigree.colRelationship")}</th><th>{t("pedigree.colSex")}</th><th>{t("pedigree.colStatus")}</th><th>{t("pedigree.colSampled")}</th></tr></thead>
            <tbody>{members.map(m => <tr key={m.id}><td><strong>{m.member_identifier}</strong>{m.is_proband && <span className="badge active" style={{ marginInlineStart: 8 }}>{t("pedigree.proband")}</span>}</td><td>{label(m.relationship_to_proband)}</td><td>{m.sex ? label(m.sex) : "—"}</td><td>{label(m.affected_status)}</td><td>{m.sampled ? "✓" : "—"}</td></tr>)}</tbody>
          </table>
        </section>
      </div> : <section className="panel empty">
        <strong>{t("pedigree.none")}</strong>
        <Link className="button secondary" href="/app/case/clinical">{t("pedigree.recordFamily")}</Link>
      </section>}
    </section>
  );
}
