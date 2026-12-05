"use client";

import { useEffect, useMemo, useState } from "react";
import { apiJson } from "../../../../lib/api-client";
import { useLanguage } from "../../../../lib/i18n";

type Member = { id: string; member_identifier: string; relationship_to_proband: string; sex: string | null; affected_status: string; is_proband: boolean; sampled: boolean };
type Relationship = { parent_member_id: string; child_member_id: string };

/** Standard pedigree symbols (Bennett et al., NSGC): square = male, circle = female, diamond = unknown; filled = affected; arrow = proband. */
export default function PedigreePage() {
  const { t } = useLanguage();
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

  const symbol = (m: Member, x: number, y: number) => {
    const fill = m.affected_status === "AFFECTED" ? "#1f2937" : m.affected_status === "UNAFFECTED" ? "#fff" : "url(#unknown)";
    const sex = (m.sex ?? "").toUpperCase();
    if (sex === "MALE") return <rect x={x - 18} y={y - 18} width={36} height={36} fill={fill} stroke="#1f2937" strokeWidth={2} />;
    if (sex === "FEMALE") return <circle cx={x} cy={y} r={19} fill={fill} stroke="#1f2937" strokeWidth={2} />;
    return <polygon points={`${x},${y - 22} ${x + 22},${y} ${x},${y + 22} ${x - 22},${y}`} fill={fill} stroke="#1f2937" strokeWidth={2} />;
  };

  return (
    <section className="page-stack">
      <header className="page-header"><div className="section-kicker">{t("pedigree.kicker")}</div><h1>{t("pedigree.title")}</h1><p>{t("pedigree.lead")}</p></header>
      {message && <p className="form-message" role="status">{message}</p>}
      <section className="panel">
        {members.length ? <svg role="img" aria-label={t("pedigree.title")} width={layout.width} height={layout.height} style={{ maxWidth: "100%" }}>
          <defs><pattern id="unknown" width="6" height="6" patternUnits="userSpaceOnUse"><path d="M0,6 L6,0" stroke="#9ca3af" /></pattern></defs>
          {relationships.map((r, i) => { const a = layout.pos.get(r.parent_member_id); const b = layout.pos.get(r.child_member_id); return a && b ? <line key={i} x1={a.x} y1={a.y + 20} x2={b.x} y2={b.y - 22} stroke="#6b7280" strokeWidth={1.5} /> : null; })}
          {members.map(m => { const p = layout.pos.get(m.id)!; return <g key={m.id}>{symbol(m, p.x, p.y)}
            {m.is_proband && <path d={`M${p.x - 40},${p.y + 30} L${p.x - 22},${p.y + 14}`} stroke="#b91c1c" strokeWidth={2.5} markerEnd="" />}
            {m.sampled && <text x={p.x + 24} y={p.y - 16} fontSize={14} fill="#047857">✓</text>}
            <text x={p.x} y={p.y + 40} textAnchor="middle" fontSize={12}>{m.member_identifier}</text>
            <text x={p.x} y={p.y + 54} textAnchor="middle" fontSize={10} fill="#6b7280">{m.relationship_to_proband}</text></g>; })}
        </svg> : <p>{t("pedigree.none")}</p>}
        <p><small>{t("pedigree.legend")}</small></p>
      </section>
    </section>
  );
}
