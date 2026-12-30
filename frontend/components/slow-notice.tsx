"use client";

import { useEffect, useState } from "react";
import { useLanguage } from "../lib/i18n";
import { watchSlowRequests } from "../lib/slow-requests";

/** Says that the program is still working, on every page: a genome opened for the first time looked frozen. */
export function SlowNotice() {
  const { t } = useLanguage();
  const [slow, setSlow] = useState(false);
  useEffect(() => watchSlowRequests(setSlow), []);
  return slow ? <div className="toast slow-notice" role="status"><span>{t("app.stillReading")}</span></div> : null;
}
