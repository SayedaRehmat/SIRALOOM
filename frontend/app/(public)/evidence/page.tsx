"use client";

import { SiteShell } from "../../../components/site-shell";
import { PilotBand, useText } from "../../../components/site-parts";
import { AGAINST_SOURCES, CRITERIA, FILES, HOW_MEASURED, PATIENTS, TIMES, type Text } from "../../../lib/site-evidence";

const CASES: Array<[file: Text, gene: string, pmid: string, place: string, shown: Text]> = [
  [["Exome, GATK", "إكسوم، GATK"], "NSUN2", "22541559", "1", ["Homozygous stop variant", "توقف مبكر، نسختان"]],
  [["Exome, DeepVariant", "إكسوم، DeepVariant"], "SUPT7L", "38592547", "1", ["Two variants in one gene", "متغيران في الجين نفسه"]],
  [["Family exome, DRAGEN", "إكسوم عائلة، DRAGEN"], "FBRSL1", "32424618", "1", ["De novo variant", "جديد لدى الطفل وغير موجود لدى الوالدين"]],
  [["Whole genome, DRAGEN", "جينوم كامل، DRAGEN"], "KIF5A", "15452312", "1", ["6 of 7 phenotypes match the disease", "6 من 7 علامات توافق المرض"]],
  [["Family genome, DRAGEN", "جينوم عائلة، DRAGEN"], "CAD", "25678555", "1", ["Compound heterozygous, one variant from each parent", "متغير من كل والد"]],
  [["Exome, DRAGEN", "إكسوم، DRAGEN"], "GLRA1", "24969041", "2", ["Missense variant, absent from gnomAD", "متغير مغلّط غير موجود في gnomAD"]],
];
export default function Evidence() {
  const { L, T } = useText();
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">{L("Results", "النتائج")}</p>
          <h1>{L("Accuracy, measured on whole genomes and 100 published patients.", "دقة مقيسة على جينومات كاملة و100 مريض منشور.")}</h1>
          <p className="lede">{L("SIRALOOM Germline compared with the reference genomes of NIST, with Ensembl, gnomAD and ClinVar, with ClinGen expert panels and with patients from the literature.",
            "قورن SIRALOOM بالجينومات المرجعية من NIST، وبـ Ensembl وgnomAD وClinVar، وبخبراء ClinGen، وبمرضى من المجلات العلمية.")}</p>
        </div></section>

        <section className="section"><div className="sl-wrap">
          <h2>{L("Agreement with the original sources", "التطابق مع المصادر الأصلية")}</h2>
          <div className="ev-table"><table>
            <thead><tr><th>{L("What was compared", "ما الذي قورن")}</th><th>{L("Source", "المصدر")}</th><th>{L("Result", "النتيجة")}</th></tr></thead>
            <tbody>{AGAINST_SOURCES.map((row) => <tr key={row.what[0]}><td>{T(row.what)}</td><td data-label={L("Source", "المصدر")}><bdi>{row.source}</bdi></td><td data-label={L("Result", "النتيجة")}><strong>{T(row.result)}</strong></td></tr>)}</tbody>
          </table></div>
        </div></section>

        <section className="section"><div className="sl-wrap ev-split">
          <div><h2>{L("100 published patients", "100 مريض منشور")}</h2>
            <p className="body">{L("Drawn at random from the GA4GH Phenopacket Store. Their variants and findings were placed into public Genome in a Bottle exomes. SIRALOOM found all 117 disease-causing variants. The causal gene was among the first five in 80 of the 100 patients.",
              "اختيروا عشوائيًا من GA4GH Phenopacket Store، ووُضعت متغيراتهم وعلاماتهم في إكسومات عامة من Genome in a Bottle. عثر SIRALOOM على المتغيرات المسببة للمرض كلها وعددها 117. وكان الجين المسبب ضمن أول خمسة لدى 80 من 100 مريض.")}</p></div>
          <div className="bars">{PATIENTS.map(({ value, text }) => <div key={value}><span>{T(text)}</span><b>{value}</b><i style={{ inlineSize: `${value}%` }} /></div>)}</div>
        </div></section>

        <section className="section"><div className="sl-wrap ev-split">
          <div><h2>{L("13,233 expert-classified variants", "13,233 متغيرًا صنّفها خبراء ClinGen")}</h2>
            <p className="body">{L("SIRALOOM classifies on its own only when the evidence is unambiguous: 299 variants, all benign, and none of them disease-causing according to ClinGen. Every other variant goes to your geneticist with its evidence prepared.",
              "لا يصنّف SIRALOOM من تلقاء نفسه إلا عندما تكون الأدلة قاطعة: 299 متغيرًا، كلها حميدة، وليس بينها ما هو مسبب للمرض وفق ClinGen. ويصل كل متغير آخر إلى أخصائي الوراثة لديك مع أدلته جاهزة.")}</p>
            <p className="body">{L("Agreement with the expert panels for four of the proposed criteria. The complete table is available on request.",
              "التطابق مع لجان الخبراء لأربعة من المعايير المقترحة. والجدول الكامل متاح عند الطلب.")}</p></div>
          <div className="bars bars-short">{CRITERIA.map(([code, share]) => <div key={code}><span dir="ltr">{code}</span><b>{share}%</b><i style={{ inlineSize: `${share}%` }} /></div>)}</div>
        </div></section>

        <section className="section"><div className="sl-wrap">
          <h2>{L("Six cases, from VCF to signed report", "ست حالات، من الملف إلى التقرير الموقّع")}</h2>
          <div className="ev-table"><table>
            <thead><tr><th>{L("File", "الملف")}</th><th>{L("Causal gene", "الجين المسبب")}</th><th>{L("Rank", "الترتيب")}</th><th>{L("Finding", "النتيجة")}</th></tr></thead>
            <tbody>{CASES.map(([file, gene, pmid, place, shown]) => <tr key={gene}><td>{T(file)}</td><td dir="ltr" className="start"><strong>{gene}</strong> <a href={`https://pubmed.ncbi.nlm.nih.gov/${pmid}/`} target="_blank" rel="noopener">PMID {pmid}</a></td><td data-label={L("Rank", "الترتيب")}>{place}</td><td>{T(shown)}</td></tr>)}</tbody>
          </table></div>
          <dl className="times">{TIMES.map(({ value, text }) => <div key={text[0]}><dt>{T(value)}</dt><dd>{T(text)}</dd></div>)}</dl>
          <p className="body">{L("One server with 16 processors.", "خادم واحد به 16 معالجًا.")} {T(HOW_MEASURED)} {L("Public genomes with the variants of published patients.", "جينومات عامة وُضعت فيها متغيرات مرضى منشورين.")}</p>
        </div></section>

        <section className="section"><div className="sl-wrap ev-split">
          <h2>{L("Example reports", "تقارير نموذجية")}</h2>
          <div className="files">{FILES.map(({ href, text }) => <a key={href} href={href} target="_blank" rel="noopener">{T(text)}</a>)}</div>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
