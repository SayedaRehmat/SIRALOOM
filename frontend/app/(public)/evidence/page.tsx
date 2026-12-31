"use client";

import { SiteShell } from "../../../components/site-shell";
import { PilotBand, useText } from "../../../components/site-parts";
import { AGAINST_SOURCES, CRITERIA, DEVELOPER_TEST, FILES, NOT_A_DEVICE, NOT_COVERED, PATIENTS, TIMES, type Text } from "../../../lib/site-evidence";

const CASES: Array<[file: Text, gene: string, pmid: string, place: string, shown: Text]> = [
  [["Exome, DRAGEN", "إكسوم، DRAGEN"], "GLRA1", "24969041", "2", ["Missense variant, not in gnomAD", "متغير مغلّط غير موجود في gnomAD"]],
  [["Exome, GATK", "إكسوم، GATK"], "NSUN2", "22541559", "1", ["Early stop, two copies", "توقف مبكر، نسختان"]],
  [["Exome, DeepVariant", "إكسوم، DeepVariant"], "SUPT7L", "38592547", "1", ["Two variants in the same gene", "متغيران في الجين نفسه"]],
  [["Family exome, DRAGEN", "إكسوم عائلة، DRAGEN"], "FBRSL1", "32424618", "1", ["New in the child, not in the parents", "جديد لدى الطفل وغير موجود لدى الوالدين"]],
  [["Whole genome, DRAGEN", "جينوم كامل، DRAGEN"], "KIF5A", "15452312", "1", ["6 of 7 findings fit the disease", "6 من 7 علامات توافق المرض"]],
  [["Family genome, DRAGEN", "جينوم عائلة، DRAGEN"], "CAD", "25678555", "1", ["One variant from each parent", "متغير من كل والد"]],
];
const LIMITS: Text[] = [
  ["No laboratory has validated SIRALOOM with its own patients yet. That is what the pilot is for.", "لم يتحقق أي مختبر بعد من SIRALOOM بمرضاه. وهذا هو هدف التجربة."],
  ["The variants of the published patients were placed into public exomes and genomes, because the files of the patients are not public.", "وُضعت متغيرات المرضى المنشورين في إكسومات وجينومات عامة، لأن ملفات المرضى أنفسهم غير منشورة."],
  ["Published variants can already be listed in ClinVar, and this helps their rank. A patient with an unknown variant is harder.", "قد تكون المتغيرات المنشورة مدرجة في ClinVar مسبقًا، وهذا يحسّن ترتيبها. أما المريض ذو المتغير غير المعروف فأصعب."],
  ["The faults found on the way were corrected, and not every test was repeated with the newest version.", "صُحّحت الأعطال التي ظهرت أثناء الاختبار، ولم يُكرَّر كل اختبار بأحدث إصدار."],
  ["The class decisions in the six cases were made to test the software, not by a geneticist.", "اتُّخذت قرارات التصنيف في الحالات الست لاختبار البرنامج، وليس من قبل أخصائي وراثة."],
  ["OMIM, HGMD, SpliceAI and CADD need a license of the laboratory. They were tested with practice files only.", "تحتاج OMIM وHGMD وSpliceAI وCADD إلى ترخيص للمختبر. واختُبرت بملفات تدريبية فقط."],
];

export default function Evidence() {
  const { L, T } = useText();
  return (
    <SiteShell>
      <main>
        <section className="page-head"><div className="sl-wrap">
          <p className="kicker">{L("Evidence", "الأدلة")}</p>
          <h1>{L("Tested against answers that others published.", "مُختبَر مقابل إجابات نشرها آخرون.")}</h1>
          <p className="lede">{L("Reference genomes of NIST, the databases themselves, ClinGen experts and patients from journals. Here is what agreed, what did not, and what nobody has tested yet.",
            "الجينومات المرجعية من NIST، وقواعد البيانات نفسها، وخبراء ClinGen، ومرضى من المجلات العلمية. هنا ما تطابق وما لم يتطابق وما لم يختبره أحد بعد.")}</p>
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
            <p className="body">{L("Drawn at random from the GA4GH Phenopacket Store and not used before. All 117 of their variants were found. The bars show where the right gene stood in the list, in the first run.",
              "اختيروا عشوائيًا من GA4GH Phenopacket Store ولم يُستخدموا من قبل. عُثر على كل متغيراتهم وعددها 117. وتبيّن الأشرطة موضع الجين الصحيح في القائمة في التشغيل الأول.")}</p>
            <p className="body">{L("The ranking was then corrected with these patients in view: 68, 84 and 90. We show the first run, because it is the fair one.", "ثم صُحّح الترتيب مع معرفة هؤلاء المرضى: 68 و84 و90. ونعرض التشغيل الأول لأنه الأكثر إنصافًا.")}</p></div>
          <div className="bars">{PATIENTS.map(({ value, text }) => <div key={value}><span>{T(text)}</span><b>{value}</b><i style={{ inlineSize: `${value}%` }} /></div>)}</div>
        </div></section>

        <section className="section"><div className="sl-wrap ev-split">
          <div><h2>{L("13,233 variants of ClinGen experts", "13,233 متغيرًا من خبراء ClinGen")}</h2>
            <p className="body">{L("The bars show how often the expert panel also used a criterion that SIRALOOM proposed. PM5 is right in little more than half of the cases, so look at it with care.",
              "تبيّن الأشرطة كم مرة استخدمت لجنة الخبراء أيضًا المعيار الذي اقترحه SIRALOOM. يصيب PM5 في ما يزيد قليلًا على نصف الحالات، فانظر إليه بعناية.")}</p>
            <p className="body">{L("Without a person, SIRALOOM gave a class to only 299 variants, all benign. Of the 289 that the experts had classified, none was pathogenic or likely pathogenic. All others went to the reviewer.",
              "دون تدخل بشري أعطى SIRALOOM تصنيفًا لـ 299 متغيرًا فقط، كلها حميدة. ومن بين 289 متغيرًا صنّفها الخبراء لم يكن أي منها ممرضًا أو مرجح الإمراض. وذهب الباقي إلى المراجع.")}</p></div>
          <div className="bars bars-short">{CRITERIA.map(([code, share]) => <div key={code}><span dir="ltr">{code}</span><b>{share}%</b><i style={{ inlineSize: `${share}%` }} /></div>)}</div>
        </div></section>

        <section className="section"><div className="sl-wrap">
          <h2>{L("Six cases, from the file to the signed report", "ست حالات، من الملف إلى التقرير الموقّع")}</h2>
          <div className="ev-table"><table>
            <thead><tr><th>{L("File", "الملف")}</th><th>{L("Gene of the patient", "جين المريض")}</th><th>{L("Place in the list", "الموضع في القائمة")}</th><th>{L("What SIRALOOM showed", "ما عرضه SIRALOOM")}</th></tr></thead>
            <tbody>{CASES.map(([file, gene, pmid, place, shown]) => <tr key={gene}><td>{T(file)}</td><td dir="ltr" className="start"><strong>{gene}</strong> <a href={`https://pubmed.ncbi.nlm.nih.gov/${pmid}/`} target="_blank" rel="noopener">PMID {pmid}</a></td><td data-label={L("Place in the list", "الموضع في القائمة")}>{place}</td><td>{T(shown)}</td></tr>)}</tbody>
          </table></div>
          <dl className="times">{TIMES.map(({ value, text }) => <div key={text[0]}><dt>{T(value)}</dt><dd>{T(text)}</dd></div>)}</dl>
          <p className="body">{L("Times on one server with 16 processors.", "الأوقات على خادم واحد به 16 معالجًا.")}</p>
        </div></section>

        <section className="section limits"><div className="sl-wrap ev-split">
          <div><h2>{L("What these tests do not show", "ما لا تُظهره هذه الاختبارات")}</h2><p className="body">{T(DEVELOPER_TEST)}</p><p className="body">{T(NOT_A_DEVICE)}</p></div>
          <ul>{LIMITS.map((text) => <li key={text[0]}>{T(text)}</li>)}<li><strong>{L("Not covered:", "غير مشمول:")}</strong> {T(NOT_COVERED)}</li></ul>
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
