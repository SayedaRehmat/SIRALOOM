"use client";

import { SiteShell } from "../../../components/site-shell";
import { PilotBand, useText } from "../../../components/site-parts";
import { AGAINST_SOURCES, CRITERIA, FILES, HOW_MEASURED, PATIENTS, TIMES, type Text } from "../../../lib/site-evidence";

const CASES: Array<[file: Text, gene: string, pmid: string, place: string, shown: Text]> = [
  [["Exome, GATK", "إكسوم، GATK"], "NSUN2", "22541559", "1", ["Early stop, two copies", "توقف مبكر، نسختان"]],
  [["Exome, DeepVariant", "إكسوم، DeepVariant"], "SUPT7L", "38592547", "1", ["Two variants in the same gene", "متغيران في الجين نفسه"]],
  [["Family exome, DRAGEN", "إكسوم عائلة، DRAGEN"], "FBRSL1", "32424618", "1", ["New in the child, not in the parents", "جديد لدى الطفل وغير موجود لدى الوالدين"]],
  [["Whole genome, DRAGEN", "جينوم كامل، DRAGEN"], "KIF5A", "15452312", "1", ["6 of 7 findings fit the disease", "6 من 7 علامات توافق المرض"]],
  [["Family genome, DRAGEN", "جينوم عائلة، DRAGEN"], "CAD", "25678555", "1", ["One variant from each parent", "متغير من كل والد"]],
  [["Exome, DRAGEN", "إكسوم، DRAGEN"], "GLRA1", "24969041", "2", ["Missense variant, not in gnomAD", "متغير مغلّط غير موجود في gnomAD"]],
];
export default function Evidence() {
  const { L, T } = useText();
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">{L("Results", "النتائج")}</p>
          <h1>{L("Measured on whole genomes and 100 published patients.", "قيس على جينومات كاملة و100 مريض منشور.")}</h1>
          <p className="lede">{L("SIRALOOM was compared with the reference genomes of NIST, with Ensembl, gnomAD and ClinVar, with ClinGen experts and with patients from journals.",
            "قورن SIRALOOM بالجينومات المرجعية من NIST، وبـ Ensembl وgnomAD وClinVar، وبخبراء ClinGen، وبمرضى من المجلات العلمية.")}</p>
        </div></section>

        <section className="section"><div className="sl-wrap">
          <h2>{L("Compared with the original source", "المقارنة مع المصدر الأصلي")}</h2>
          <div className="ev-table"><table>
            <thead><tr><th>{L("What was compared", "ما الذي قورن")}</th><th>{L("Source", "المصدر")}</th><th>{L("Result", "النتيجة")}</th></tr></thead>
            <tbody>{AGAINST_SOURCES.map((row) => <tr key={row.what[0]}><td>{T(row.what)}</td><td data-label={L("Source", "المصدر")}><bdi>{row.source}</bdi></td><td data-label={L("Result", "النتيجة")}><strong>{T(row.result)}</strong></td></tr>)}</tbody>
          </table></div>
        </div></section>

        <section className="section"><div className="sl-wrap ev-split">
          <div><h2>{L("100 published patients", "100 مريض منشور")}</h2>
            <p className="body">{L("Drawn at random from the GA4GH Phenopacket Store. Their variants and findings were placed into public Genome in a Bottle exomes. SIRALOOM found all 117 disease-causing variants, and the bars show where the right gene stood in the list.",
              "اختيروا عشوائيًا من GA4GH Phenopacket Store، ووُضعت متغيراتهم وعلاماتهم في إكسومات عامة من Genome in a Bottle. عثر SIRALOOM على المتغيرات المسببة للمرض كلها وعددها 117، وتبيّن الأشرطة موضع الجين الصحيح في القائمة.")}</p></div>
          <div className="bars">{PATIENTS.map(({ value, text }) => <div key={value}><span>{T(text)}</span><b>{value}</b><i style={{ inlineSize: `${value}%` }} /></div>)}</div>
        </div></section>

        <section className="section"><div className="sl-wrap ev-split">
          <div><h2>{L("13,233 variants of ClinGen experts", "13,233 متغيرًا من خبراء ClinGen")}</h2>
            <p className="body">{L("SIRALOOM gives a class by itself only when the evidence is clear, and sends everything else to your geneticist. None of the disease-causing variants of the experts was called benign.",
              "لا يعطي SIRALOOM تصنيفًا من تلقاء نفسه إلا عندما تكون الأدلة واضحة، ويحيل كل ما عدا ذلك إلى أخصائي الوراثة لديك. ولم يُصنَّف أي من متغيرات الخبراء المسببة للمرض حميدًا.")}</p>
            <p className="body">{L("The bars show, for four criteria, how often the expert panel used the criterion that SIRALOOM proposed. The complete table is available on request.",
              "تبيّن الأشرطة، لأربعة معايير، كم مرة استخدمت لجنة الخبراء المعيار الذي اقترحه SIRALOOM. والجدول الكامل متاح عند الطلب.")}</p></div>
          <div className="bars bars-short">{CRITERIA.map(([code, share]) => <div key={code}><span dir="ltr">{code}</span><b>{share}%</b><i style={{ inlineSize: `${share}%` }} /></div>)}</div>
        </div></section>

        <section className="section"><div className="sl-wrap">
          <h2>{L("Six cases, from the file to the signed report", "ست حالات، من الملف إلى التقرير الموقّع")}</h2>
          <div className="ev-table"><table>
            <thead><tr><th>{L("File", "الملف")}</th><th>{L("Gene of the patient", "جين المريض")}</th><th>{L("Place in the list", "الموضع في القائمة")}</th><th>{L("What SIRALOOM showed", "ما عرضه SIRALOOM")}</th></tr></thead>
            <tbody>{CASES.map(([file, gene, pmid, place, shown]) => <tr key={gene}><td>{T(file)}</td><td dir="ltr" className="start"><strong>{gene}</strong> <a href={`https://pubmed.ncbi.nlm.nih.gov/${pmid}/`} target="_blank" rel="noopener">PMID {pmid}</a></td><td data-label={L("Place in the list", "الموضع في القائمة")}>{place}</td><td>{T(shown)}</td></tr>)}</tbody>
          </table></div>
          <dl className="times">{TIMES.map(({ value, text }) => <div key={text[0]}><dt>{T(value)}</dt><dd>{T(text)}</dd></div>)}</dl>
          <p className="body">{L("One server with 16 processors.", "خادم واحد به 16 معالجًا.")} {T(HOW_MEASURED)} {L("Public genomes with the variants of published patients.", "جينومات عامة وُضعت فيها متغيرات مرضى منشورين.")}</p>
        </div></section>

        <section className="section"><div className="sl-wrap ev-split">
          <h2>{L("Read the documents", "اقرأ المستندات")}</h2>
          <div className="files">{FILES.map(({ href, text }) => <a key={href} href={href} target="_blank" rel="noopener">{T(text)}</a>)}</div>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
