"use client";
import { useState } from "react";
import { apiJson } from "../lib/api-client";
import { useLanguage } from "../lib/i18n";

/** Opens the patient's reads at this variant in IGV or the laboratory's viewer. */
export function OpenReads({ analysisId, variantId }: { analysisId: string; variantId: string }) {
  const { t, say } = useLanguage();
  const [note, setNote] = useState("");
  const open = async () => {
    setNote("");
    // Opened at the click, before the address is known: a browser blocks windows that open later by themselves.
    const view = window.open("about:blank", "siraloom-reads");
    try {
      const found = await apiJson(`/analyses/${analysisId}/variants/${variantId}/reads-address`);
      if (found.url && view) { view.opener = null; view.location.href = found.url; }
      else view?.close();
      setNote([found.note && say(found.note), !view && t("reads.blocked"), found.url && !found.own_viewer && t("reads.igv")].filter(Boolean).join(" · "));
    } catch (e) { view?.close(); setNote(e instanceof Error ? say(e.message) : t("reads.failed")); }
  };
  return <><button type="button" className="text-button" data-opens="elsewhere" onClick={() => void open()}>{t("reads.open")}</button>{note && <small role="status" style={{ display: "block" }}>{note}</small>}</>;
}
