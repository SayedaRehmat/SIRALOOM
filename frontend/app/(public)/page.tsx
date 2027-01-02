"use client";

import Link from "next/link";
import { WovenWordmark } from "../../components/brand";
import { SiteShell } from "../../components/site-shell";
import { Capabilities, PilotBand, Screen, useText } from "../../components/site-parts";
import { HEADLINE, HOW_MEASURED, ROLES, WORKS_WITH, type Text } from "../../lib/site-evidence";

const WORK: Array<{ title: Text; text: Text; screen: [string, number, number]; alt: Text }> = [
  { title: ["Classification you can defend", "تصنيف يمكنك الدفاع عنه"], screen: ["points", 736, 318],
    text: ["Every ACMG/AMP criterion shows its evidence, strength and source. Your geneticist accepts, adjusts or rejects it, and sees what would change the class.", "يعرض كل معيار ACMG/AMP دليله وقوته ومصدره. ويقبله أخصائي الوراثة أو يعدّله أو يرفضه، ويرى ما الذي قد يغيّر التصنيف."],
    alt: ["ACMG/AMP evidence points: total 5; one point is missing for likely pathogenic", "نقاط أدلة ACMG/AMP: المجموع 5؛ تنقص نقطة واحدة لتصنيف مرجح الإمراض"] },
  { title: ["Reports ready for the clinician", "تقارير جاهزة للطبيب"], screen: ["report", 910, 1287],
    text: ["Findings, interpretation, methods and sources in one signed document, in English or Arabic, drafted from the decisions your geneticist made.", "النتائج والتفسير والطرق والمصادر في مستند واحد موقّع، بالإنجليزية أو العربية، يُصاغ من قرارات أخصائي الوراثة لديك."],
    alt: ["First page of a signed report of a demonstration patient", "الصفحة الأولى من تقرير موقّع لمريض توضيحي"] },
  { title: ["Cases that stay current", "حالات تبقى محدّثة"], screen: ["inbox", 1096, 366],
    text: ["When ClinVar changes, SIRALOOM checks your finished cases and names the patients and variants that deserve a second look.", "عندما يتغيّر ClinVar، يفحص SIRALOOM حالاتك المنتهية ويسمّي المرضى والمتغيرات التي تستحق نظرة ثانية."],
    alt: ["Reanalysis inbox: a finished case with the variants that ClinVar now lists as disease-causing", "صندوق إعادة التحليل: حالة منتهية مع المتغيرات التي يدرجها ClinVar الآن كمسببة للمرض"] },
];

export default function Home() {
  const { L, T } = useText();
  return (
    <SiteShell showLanguageSwitcher>
      <main>
        <section className="hero3"><div className="sl-wrap">
          <WovenWordmark light width={820} height={128} />
          <h1>{L("Genomic interpretation your laboratory can stand behind.", "تفسير جينومي يقف مختبرك خلفه بثقة.")}</h1>
          <p className="lede">{L("SIRALOOM takes panels, exomes, genomes and families from VCF to signed report, on your own infrastructure, with the evidence behind every classification.",
            "ينقل SIRALOOM اللوحات والإكسوم والجينوم والعائلات من ملف VCF إلى التقرير الموقّع، على بنيتك التحتية، مع الأدلة وراء كل تصنيف.")}</p>
          <div className="hero-actions">
            <Link className="btn btn-light btn-lg" href="/contact">{L("Request a pilot", "اطلب تجربة")}</Link>
            <Link className="btn btn-outline btn-lg" href="/demo">{L("Watch the video", "شاهد الفيديو")}</Link>
          </div>
          <Screen eager name="workspace" width={1130} height={479}
            alt={L("The SIRALOOM review page of a demonstration case: a variant with its class, its reads and the laboratory's earlier decisions", "صفحة المراجعة في SIRALOOM لحالة توضيحية: متغير مع تصنيفه وقراءاته وقرارات المختبر السابقة")} />
        </div></section>

        <section className="works"><div className="sl-wrap">
          <p>{L("Works with the callers, databases and standards your laboratory already uses", "يعمل مع أدوات الاستدعاء وقواعد البيانات والمعايير التي يستخدمها مختبرك")}</p>
          <ul dir="ltr">{WORKS_WITH.map((name) => <li key={name}>{name}</li>)}</ul>
        </div></section>

        <section className="section numbers"><div className="sl-wrap">
          <h2>{L("Accuracy measured against the sources you trust.", "دقة مقيسة مقابل المصادر التي تثق بها.")}</h2>
          <dl>{HEADLINE.map(({ value, text }) => <div key={text[0]}><dt>{T(value)}</dt><dd>{T(text)}</dd></div>)}</dl>
          <p className="body">{T(HOW_MEASURED)} {L("Published patients: their variants in public reference genomes.", "المرضى المنشورون: متغيراتهم في جينومات مرجعية عامة.")} <Link className="text-link" href="/evidence">{L("See all results", "شاهد كل النتائج")}</Link></p>
        </div></section>

        <section className="section"><div className="sl-wrap show show-wide">
          {WORK.map(({ title, text, screen, alt }) => <article key={title[0]}>
            <div><h2>{T(title)}</h2><p className="body">{T(text)}</p></div>
            <Screen name={screen[0]} width={screen[1]} height={screen[2]} alt={T(alt)} /></article>)}
        </div></section>

        <Capabilities />

        <section className="section"><div className="sl-wrap">
          <div className="section-head"><h2>{L("Built for everyone who signs, runs or answers for a case.", "مصمم لكل من يوقّع الحالة أو يشغّلها أو يُسأل عنها.")}</h2></div>
          <div className="reasons">{ROLES.map(({ title, text }) => <div key={title[0]}><h3>{T(title)}</h3><p className="body">{T(text)}</p></div>)}</div>
        </div></section>

        <section className="proof secure"><div className="sl-wrap">
          <div><h2>{L("Patient data never leave your laboratory.", "بيانات المرضى لا تغادر مختبرك أبدًا.")}</h2>
            <p>{L("SIRALOOM is installed on your servers with Docker, Kubernetes or Apptainer, with single sign-on, roles for every case and an audit trail that reveals tampering.",
              "يُثبَّت SIRALOOM على خوادمك باستخدام Docker أو Kubernetes أو Apptainer، مع دخول موحد وأدوار لكل حالة وسجل تدقيق يكشف العبث.")}</p></div>
          <Link className="btn btn-light btn-lg" href="/security">{L("Security and privacy", "الأمن والخصوصية")}</Link>
        </div></section>
        <PilotBand />
      </main>
    </SiteShell>
  );
}
