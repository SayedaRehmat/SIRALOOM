/** The connection can also end after the answer began, in the middle of a large file: the browser then only says "Failed to fetch". */
function sayBreakWhileReading(response: Response, message: () => string): Response {
  for (const name of ["blob", "json", "text"] as const) {
    const read = response[name].bind(response) as () => Promise<never>;
    response[name] = () => read().catch((error: unknown) => { throw error instanceof TypeError ? new TypeError(message(), { cause: error }) : error; });
  }
  return response;
}

/** A short break of the network (Wi-Fi change, docking, a restart of the web server) must not empty a page.
 *  Reading is repeated twice; writing never, because the server may have received it. The reason is said in plain words. */
export function repeatReadsAfterNetworkBreak(message: () => string) {
  const marked = window as unknown as { siraloomFetch?: boolean };
  if (typeof window === "undefined" || marked.siraloomFetch) return;
  marked.siraloomFetch = true;
  const send = window.fetch.bind(window);
  window.fetch = async (input, init) => {
    const request = input instanceof Request ? input : null;
    const reading = (init?.method ?? request?.method ?? "GET").toUpperCase() === "GET";
    for (let attempt = 0; ; attempt += 1) {
      try { return sayBreakWhileReading(await send(input, init), message); }
      catch (error) {
        const stopped = init?.signal?.aborted || request?.signal?.aborted || (error as Error)?.name === "AbortError";
        if (stopped) throw error;
        if (reading && attempt < 2) { await new Promise((done) => setTimeout(done, 700 * (attempt + 1))); continue; }
        throw new TypeError(message(), { cause: error });
      }
    }
  };
}
