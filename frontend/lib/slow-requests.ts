/** Tells when a request to SIRALOOM has been waiting for longer than `after` milliseconds, and when none is any more. */
export function watchSlowRequests(tell: (slow: boolean) => void, after = 4000): () => void {
  const original = window.fetch;
  const waiting = new Set<symbol>();
  const watched: typeof window.fetch = async (input, init) => {
    const address = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = init?.method ?? (input instanceof Request ? input.method : "GET");
    if (!address.includes("/api/v1/") || method.toUpperCase() !== "GET") return original(input, init);
    const id = Symbol();
    const timer = window.setTimeout(() => { waiting.add(id); tell(true); }, after);
    try {
      return await original(input, init);
    } finally {
      window.clearTimeout(timer);
      if (waiting.delete(id) && waiting.size === 0) tell(false);
    }
  };
  window.fetch = watched;
  return () => { if (window.fetch === watched) window.fetch = original; };
}
