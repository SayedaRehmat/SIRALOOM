"use client";

import Link from "next/link";
import { SiteShell } from "../../components/site-shell";
import { PilotBand, Screen, useText } from "../../components/site-parts";
import { WovenWordmark } from "../../components/brand";
import { DEVELOPER_TEST, HEADLINE, NOT_COVERED, type Text } from "../../lib/site-evidence";

const WORK: Array<{ title: Text; text: Text; screen: [string, number, number]; alt: Text; wide?: boolean }> = [
  { title: ["Nothing disappears from the file", "لا يختفي شيء من الملف"], wide: true, screen: ["records", 1096, 238],
    text: ["Every record is interpreted, or listed with the reason why not. Files from DRAGEN, GATK and DeepVariant were tested.", "يُفسَّر كل سجل، أو يُدرج مع سبب عدم تفسيره. اختُبرت ملفات من DRAGEN وGATK وDeepVariant."],
    alt: ["Table: 6,721,277 records in the file, 6,800,079 variants interpreted, the others listed by kind", "جدول: 6,721,277 سجلًا في الملف، و6,800,079 متغيرًا فُسّر، والباقي مدرج حسب النوع"] },
  { title: ["Each criterion with its reason", "كل معيار مع سببه"], screen: ["points", 736, 318],
    text: ["ACMG/AMP criteria are proposed from the evidence. The geneticist accepts, changes or rejects each one, and sees what would change the class.", "تُقترح معايير ACMG/AMP من الأدلة. يقبل أخصائي الوراثة كل معيار أو يغيّره أو يرفضه، ويرى ما الذي قد يغيّر التصنيف."],
    alt: ["ACMG/AMP evidence points: total 5; one point is missing for likely pathogenic", "نقاط أدلة ACMG/AMP: المجموع 5؛ تنقص نقطة واحدة لتصنيف مرجح الإمراض"] },
  { title: ["New data finds old cases", "البيانات الجديدة تصل إلى الحالات القديمة"], screen: ["inbox", 1096, 366],
    text: ["When ClinVar or another source changes, SIRALOOM compares the finished cases and names the variants that are different now.", "عندما يتغيّر ClinVar أو مصدر آخر، يقارن SIRALOOM الحالات المنتهية ويسمّي المتغيرات التي اختلفت."],
    alt: ["Reanalysis inbox: a finished case with the variants that ClinVar now lists as disease-causing", "صندوق إعادة التحليل: حالة منتهية مع المتغيرات التي يدرجها ClinVar الآن كمسببة للمرض"] },
];
const REASONS: Array<{ title: Text; text: Text }> = [
  { title: ["On your own server", "على خادمك"], text: ["Patient data stays in the laboratory. Once the reference data are installed, it can work without the internet.", "تبقى بيانات المرضى في المختبر. ويمكنه العمل دون إنترنت بعد تثبيت البيانات المرجعية."] },
  { title: ["Every version is recorded", "كل إصدار مسجّل"], text: ["Each result names the tool, the database release and the person behind it.", "تذكر كل نتيجة الأداة ونسخة قاعدة البيانات والشخص المسؤول عنها."] },
  { title: ["English and Arabic", "الإنجليزية والعربية"], text: ["All pages, messages and the patient's report, with Arabic written from right to left.", "كل الصفحات والرسائل وتقرير المريض، مع كتابة العربية من اليمين إلى اليسار."] },
  { title: ["Prices in the open", "أسعار معلنة"], text: ["Plans start at $499 a month. All functions are in every plan.", "تبدأ الخطط من 499 دولارًا شهريًا. وكل الوظائف متاحة في كل خطة."] },
];

export default function Home() {
  const { L, T } = useText();
  return (
    <SiteShell showLanguageSwitcher>
      <main>
        <section className="hero2"><div className="sl-wrap">
          <div className="hero2-text">
            <p className="kicker">{L("The platform for genomic laboratories", "منصة المختبرات الجينومية")}</p>
            <h1>{L("From VCF to signed report, on your own server.", "من ملف VCF إلى التقرير الموقّع، على خادمك.")}</h1>
            <p className="lede">{L("The first application on SIRALOOM interprets inherited single nucleotide variants and small indels from panels, exomes, genomes and families. It shows the reason for every step, and your geneticist decides.",
              "يفسّر التطبيق الأول على SIRALOOM المتغيرات الوراثية المفردة والإدخالات والحذوفات الصغيرة من اللوحات والإكسوم والجينوم والعائلات. ويعرض سبب كل خطوة، والقرار لأخصائي الوراثة لديك.")}</p>
            <div className="hero-actions">
              <Link className="btn btn-primary btn-lg" href="/contact">{L("Ask for a free pilot", "اطلب تجربة مجانية")}</Link>
              <Link className="btn btn-quiet btn-lg" href="/evidence">{L("See the test results", "شاهد نتائج الاختبارات")}</Link>
            </div>
          </div>
          <Screen eager name="triage" width={1062} height={302}
            alt={L("Most likely diagnosis: CAD in first place, with the reasons, and one variant from each parent", "التشخيص الأرجح: جين CAD في المرتبة الأولى مع الأسباب، ومتغير من كل والد")}
            caption={L("A real screen: a family genome with 6.8 million variants. The gene of the published patient is first, with the reasons. Public genomes of Genome in a Bottle; the variants of the patient were placed into them.",
              "شاشة حقيقية: جينوم عائلة فيه 6.8 مليون متغير. جين المريض المنشور في المرتبة الأولى مع الأسباب. جينومات عامة من Genome in a Bottle وُضعت فيها متغيرات المريض.")} />
        </div></section>

        <section className="proof" aria-label={L("Test results", "نتائج الاختبارات")}><div className="sl-wrap">
          <dl>{HEADLINE.map(({ value, text }) => <div key={text[0]}><dt>{T(value)}</dt><dd>{T(text)}</dd></div>)}</dl>
          <p>{T(DEVELOPER_TEST)} <Link href="/evidence">{L("How it was tested, and what was not", "كيف اختُبر، وما الذي لم يُختبر")}</Link></p>
        </div></section>

        <section className="section"><div className="sl-wrap">
          <div className="section-head"><h2>{L("A decision you can explain to anyone.", "قرار يمكنك شرحه لأي شخص.")}</h2>
            <p className="body">{L("Interpretation is a long chain: a file, databases, rules, people. SIRALOOM keeps the whole chain in one place, so a question asked years later still has an answer.",
              "التفسير سلسلة طويلة: ملف وقواعد بيانات وقواعد وأشخاص. يحفظ SIRALOOM السلسلة كاملة في مكان واحد، فيبقى للسؤال جواب حتى بعد سنوات.")}</p></div>
          <div className="work">{WORK.map(({ title, text, screen, alt, wide }) => <article key={title[0]} className={wide ? "wide" : undefined}>
            <div><h3>{T(title)}</h3><p className="body">{T(text)}</p></div>
            <Screen name={screen[0]} width={screen[1]} height={screen[2]} alt={T(alt)} /></article>)}</div>
        </div></section>

        <section className="section"><div className="sl-wrap reasons">
          {REASONS.map(({ title, text }) => <div key={title[0]}><h3>{T(title)}</h3><p className="body">{T(text)}</p></div>)}
        </div></section>

        <section className="section platform-strip"><div className="sl-wrap">
          <WovenWordmark width={980} height={96} />
          <div className="section-head"><h2>{L("One platform. Germline is the first application.", "منصة واحدة. وGermline أول تطبيقاتها.")}</h2>
            <div><p className="body">{L("The case record, the workflow engine, the reference data, the roles and the audit history belong to the platform. An application adds the science for one kind of analysis.",
              "سجل الحالة ومحرك سير العمل والبيانات المرجعية والأدوار وسجل التدقيق جزء من المنصة. ويضيف كل تطبيق العلم اللازم لنوع واحد من التحليل.")}</p>
              <p className="body" style={{ marginTop: 12 }}><strong>{L("Not covered today:", "غير مشمول اليوم:")}</strong> {T(NOT_COVERED)}</p>
              <Link className="btn btn-quiet" href="/services" style={{ marginTop: 20 }}>{L("How the platform is built", "كيف بُنيت المنصة")}</Link></div></div>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
