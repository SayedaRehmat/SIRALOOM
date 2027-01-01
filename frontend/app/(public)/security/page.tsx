"use client";

import { SiteShell } from "../../../components/site-shell";
import { PilotBand, useText } from "../../../components/site-parts";
import { SECURITY } from "../../../lib/site-evidence";

export default function Security() {
  const { L, T } = useText();
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <h1>{L("Security designed for patient data.", "أمن مصمم لبيانات المرضى.")}</h1>
          <p className="lede">{L("SIRALOOM runs inside your laboratory, under your policies. Each control below is enforced by the software and covered by automated tests.",
            "يعمل SIRALOOM داخل مختبرك ووفق سياساتك. وكل ضابط أدناه يفرضه البرنامج وتغطيه اختبارات آلية.")}</p>
        </div></section>
        <section className="section"><div className="sl-wrap controls">
          {SECURITY.map(({ title, points }) => <div key={title[0]}><h2>{T(title)}</h2><ul>{points.map((point) => <li key={point[0]}>{T(point)}</li>)}</ul></div>)}
        </div></section>
        <section className="section"><div className="sl-wrap ev-split">
          <h2>{L("For your security review", "لمراجعة الأمن لديك")}</h2>
          <p className="body" style={{ marginTop: 0 }}>{L("We provide a control-by-control evidence file, arranged along the questions of ISO 15189, the HIPAA Security Rule and GDPR Article 32, for your laboratory's own assessment.",
            "نقدّم ملف أدلة لكل ضابط على حدة، مرتبًا وفق أسئلة ISO 15189 وقاعدة الأمن في HIPAA والمادة 32 من GDPR، لتقييم مختبرك.")}</p>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
