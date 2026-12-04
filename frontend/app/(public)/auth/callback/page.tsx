"use client";

import { useEffect, useState } from "react";
import { Brand } from "../../../../components/brand";
import { getAccessToken, oidcCompleteSignIn } from "../../../../lib/auth-client";
import { useLanguage } from "../../../../lib/i18n";
import { safeRedirectPath } from "../../../../lib/safe-redirect.mjs";
import { resolveSessionDestination } from "../../../../lib/session";

export default function OidcCallback() {
  const { t } = useLanguage();
  const [message, setMessage] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const redirectAfter = safeRedirectPath(await oidcCompleteSignIn(window.location.search));
        const token = await getAccessToken();
        if (!token) throw new Error(t("auth.failed"));
        // An unprovisioned identity continues to first-laboratory setup or waits for an invitation.
        const destination = await resolveSessionDestination(token, "/onboarding?mode=organization", redirectAfter ?? "/app/dashboard");
        window.location.replace(destination);
      } catch (error) {
        setMessage(error instanceof Error ? error.message : t("auth.failed"));
      }
    })();
  }, [t]);

  return (
    <main className="auth-page"><Brand /><section className="auth-card">
      <p className="eyebrow">{t("auth.secure")}</p>
      <h1>{message ? t("auth.failed") : t("session.checking")}</h1>
      {message && <><p className="form-message" role="alert">{message}</p><a className="button" href="/login">{t("onboarding.returnSignIn")}</a></>}
    </section></main>
  );
}
