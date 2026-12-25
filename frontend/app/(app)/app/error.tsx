"use client";

import { useLanguage } from "../../../lib/i18n";

/** One page that fails must not leave the user in front of an empty screen: the menu stays usable. */
export default function AppError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const { t } = useLanguage();
  return (
    <main className="page">
      <section className="panel">
        <h2>{t("workspace.pageError")}</h2>
        <p>{t("workspace.pageErrorHelp")}</p>
        <p><code>{error.message.slice(0, 200)}</code></p>
        <button type="button" className="primary" onClick={reset}>{t("workspace.pageErrorRetry")}</button>
      </section>
    </main>
  );
}
