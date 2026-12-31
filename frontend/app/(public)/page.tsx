"use client";

import Link from "next/link";
import { SiteShell } from "../../components/site-shell";
import { Capabilities, PilotBand, Screen, useText } from "../../components/site-parts";
import { WovenWordmark } from "../../components/brand";
import { HEADLINE, HOW_MEASURED, type Text } from "../../lib/site-evidence";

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
              <Link className="btn btn-quiet btn-lg" href="/evidence">{L("See the results", "شاهد النتائج")}</Link>
            </div>
          </div>
          <Screen eager name="triage" width={1062} height={302}
            alt={L("Most likely diagnosis: CAD in first place, with the reasons, and one variant from each parent", "التشخيص الأرجح: جين CAD في المرتبة الأولى مع الأسباب، ومتغير من كل والد")}
            caption={L("A real screen: a family genome with 6.8 million variants. The gene of the published patient is first, with the reasons. Public genomes of Genome in a Bottle; the variants of the patient were placed into them.",
              "شاشة حقيقية: جينوم عائلة فيه 6.8 مليون متغير. جين المريض المنشور في المرتبة الأولى مع الأسباب. جينومات عامة من Genome in a Bottle وُضعت فيها متغيرات المريض.")} />
        </div></section>

        <section className="proof" aria-label={L("Results", "النتائج")}><div className="sl-wrap">
          <dl>{HEADLINE.map(({ value, text }) => <div key={text[0]}><dt>{T(value)}</dt><dd>{T(text)}</dd></div>)}</dl>
          <p>{T(HOW_MEASURED)} <Link href="/evidence">{L("See all results", "شاهد كل النتائج")}</Link></p>
        </div></section>

        <section className="section"><div className="sl-wrap">
          <div className="section-head"><h2>{L("A decision you can explain to anyone.", "قرار يمكنك شرحه لأي شخص.")}</h2>
            <p className="body">{L("Interpretation is a long chain: a file, databases, rules, people. SIRALOOM keeps the whole chain in one place, so a question asked years later still has an answer.",
              "التفسير سلسلة طويلة: ملف وقواعد بيانات وقواعد وأشخاص. يحفظ SIRALOOM السلسلة كاملة في مكان واحد، فيبقى للسؤال جواب حتى بعد سنوات.")}</p></div>
          <div className="work">{WORK.map(({ title, text, screen, alt, wide }) => <article key={title[0]} className={wide ? "wide" : undefined}>
            <div><h3>{T(title)}</h3><p className="body">{T(text)}</p></div>
            <Screen name={screen[0]} width={screen[1]} height={screen[2]} alt={T(alt)} /></article>)}</div>
        </div></section>

        <Capabilities />

        <section className="section platform-strip"><div className="sl-wrap">
          <WovenWordmark width={980} height={96} />
          <div className="section-head"><h2>{L("One platform. Germline is the first application.", "منصة واحدة. وGermline أول تطبيقاتها.")}</h2>
            <div><p className="body">{L("The case record, the workflow engine, the reference data, the roles and the audit history belong to the platform. An application adds the science for one kind of analysis.",
              "سجل الحالة ومحرك سير العمل والبيانات المرجعية والأدوار وسجل التدقيق جزء من المنصة. ويضيف كل تطبيق العلم اللازم لنوع واحد من التحليل.")}</p>
              <Link className="btn btn-quiet" href="/services" style={{ marginTop: 20 }}>{L("How the platform is built", "كيف بُنيت المنصة")}</Link></div></div>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
