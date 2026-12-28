"use client";
import { useEffect, useRef } from "react";

/** Reads again every few seconds while the page is in front, and at once when the person comes back to it. */
export function useLive(read: () => unknown, seconds: number) {
  const latest = useRef(read);
  useEffect(() => { latest.current = read; });
  useEffect(() => {
    const again = () => { if (document.visibilityState === "visible") void latest.current(); };
    const timer = window.setInterval(again, seconds * 1000);
    document.addEventListener("visibilitychange", again);
    return () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", again); };
  }, [seconds]);
}
