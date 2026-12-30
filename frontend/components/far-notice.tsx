"use client";

import { useEffect, useState } from "react";
import { useLanguage } from "../lib/i18n";

const NOTICES = "main .notice, main [role=alert], main [role=status], main .error, main .form-error";
const ANSWER_WITHIN = 20_000;

/** Repeats an answer that appears where nobody sees it: on a long page a refused button looked as if it did nothing. */
export function FarNotice() {
  const { t } = useLanguage();
  const [text, setText] = useState("");
  useEffect(() => {
    let pressed = 0;
    let page = "";
    let before = new Set<string>();
    const read = () => Array.from(document.querySelectorAll<HTMLElement>(NOTICES)).filter(e => !e.closest(".toast") && !e.querySelector(NOTICES.replaceAll("main ", "")));
    const press = (event: Event) => {
      if (event.type === "click" && !(event.target as HTMLElement).closest?.("button:not(.toast button)")) return;
      pressed = Date.now(); page = window.location.pathname; before = new Set(read().map(e => e.innerText.trim())); setText("");
    };
    const look = () => {
      if (!pressed || Date.now() - pressed > ANSWER_WITHIN || page !== window.location.pathname) return;
      const fresh = read().filter(e => e.innerText.trim() && !before.has(e.innerText.trim()) && e.getClientRects().length > 0);
      const seen = (e: HTMLElement) => { const box = e.getBoundingClientRect(); return box.bottom > 60 && box.top < window.innerHeight - 20; };
      if (fresh.length && !fresh.some(seen)) setText(fresh.map(e => e.innerText.trim()).join("\n"));
      fresh.forEach(e => before.add(e.innerText.trim()));
    };
    let timer = 0;
    const observer = new MutationObserver(() => { window.clearTimeout(timer); timer = window.setTimeout(look, 150); });
    observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    document.addEventListener("click", press, true);
    document.addEventListener("change", press, true);
    return () => { observer.disconnect(); window.clearTimeout(timer); document.removeEventListener("click", press, true); document.removeEventListener("change", press, true); };
  }, []);
  if (!text) return null;
  return <div className="toast" role="alert"><span style={{ whiteSpace: "pre-line" }}>{text.length > 600 ? `${text.slice(0, 600)}…` : text}</span>
    <button className="ghost" type="button" aria-label={t("review.dismiss")} onClick={() => setText("")}>×</button></div>;
}
