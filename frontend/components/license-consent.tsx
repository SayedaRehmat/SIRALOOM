"use client";

import agreement from "../lib/license-agreement.json";
import { useLanguage } from "../lib/i18n";

export const TERMS_VERSION = agreement.version;

/** The whole text of the license agreement, as on the page /license-agreement and in the installer. */
export function AgreementText() {
  const { language } = useLanguage();
  const pick = (value: { en: string; ar: string }) => (language === "ar" ? value.ar : value.en);
  return <ol className="agreement-text">{agreement.sections.map((section, index) => <li key={index}>
    <strong>{pick(section.heading)}</strong>
    {section.body.map((paragraph, i) => <p key={i}>{pick(paragraph)}</p>)}
  </li>)}</ol>;
}

/** Nothing goes on before this box is ticked. The server refuses as well (backend/app/platform/terms.py). */
export function LicenseConsent({ accepted, onChange, laboratory = false }: { accepted: boolean; onChange: (accepted: boolean) => void; laboratory?: boolean }) {
  const { t, language } = useLanguage();
  return <div className="license-consent">
    <strong>{language === "ar" ? agreement.title.ar : agreement.title.en}</strong>
    <div className="agreement-box" tabIndex={0} role="region" aria-label={t("terms.title")}><AgreementText /></div>
    <label className="consent-line"><input type="checkbox" checked={accepted} onChange={e => onChange(e.target.checked)} required />
      <span>{t(laboratory ? "terms.acceptLaboratory" : "terms.accept")}</span></label>
    <small><a href="/license-agreement" target="_blank" rel="noopener">{t("terms.openPage")}</a> · <a href="/privacy" target="_blank" rel="noopener">{t("terms.privacy")}</a></small>
  </div>;
}
