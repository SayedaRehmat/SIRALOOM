/** How many readings were started and how many still run, for the answer to a button that changes nothing. */
export const readings = { started: 0, running: 0, other: 0 };
const A_FILE = /download|export|fhir|csv|submission|\.pdf/i;

/** Tells when a request to SIRALOOM has been waiting for longer than `after` milliseconds, and when none is any more. */
export function watchSlowRequests(tell: (slow: boolean) => void, after = 4000): () => void {
  const original = window.fetch;
  const waiting = new Set<symbol>();
  const watched: typeof window.fetch = async (input, init) => {
    const address = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = init?.method ?? (input instanceof Request ? input.method : "GET");
    if (!address.includes("/api/v1/") || method.toUpperCase() !== "GET") { readings.other += 1; return original(input, init); }
    if (A_FILE.test(address)) readings.other += 1;
    const id = Symbol();
    readings.started += 1; readings.running += 1;
    const timer = window.setTimeout(() => { waiting.add(id); tell(true); }, after);
    try {
      return await original(input, init);
    } finally {
      readings.running -= 1;
      window.clearTimeout(timer);
      if (waiting.delete(id) && waiting.size === 0) tell(false);
    }
  };
  window.fetch = watched;
  return () => { if (window.fetch === watched) window.fetch = original; };
}
