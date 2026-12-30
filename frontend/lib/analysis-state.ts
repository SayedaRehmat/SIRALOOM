"use client";
import { useSyncExternalStore } from "react";

/** Is the analysis that is open finished? The case bar knows; the lists below ask, because an empty list means nothing before. */
let state: boolean | null = null;   // null: not known yet
const listeners = new Set<() => void>();
export function setAnalysisFinished(next: boolean | null) { if (next !== state) { state = next; listeners.forEach(tell => tell()); } }
const subscribe = (tell: () => void) => { listeners.add(tell); return () => { listeners.delete(tell); }; };
export const useAnalysisFinished = () => useSyncExternalStore(subscribe, () => state, () => null);
