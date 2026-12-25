export interface Probe {
  path: string;
  code?: number;
  elapsed: number;
  ok: boolean;
  error?: string;
  revision?: string;
  journal?: string;
  foreign_keys?: boolean;
  fts5?: boolean;
}

async function probe(path: string, expected: string): Promise<Probe> {
  const start = performance.now();
  const elapsed = () => Math.round(performance.now() - start);
  let code: number | undefined;
  try {
    const response = await fetch(path, {
      cache: "no-store",
      signal: AbortSignal.timeout(6000),
    });
    code = response.status;
    if (!response.headers.get("content-type")?.includes("application/json")) {
      throw new Error("Expected JSON. Check the Vite proxy and backend.");
    }
    const data = await response.json();
    const ok = response.ok && data.status === expected;
    return {
      path,
      code,
      elapsed: elapsed(),
      ok,
      revision: data.revision,
      journal: data.journal,
      foreign_keys: data.foreign_keys,
      fts5: data.fts5,
      error: ok
        ? undefined
        : "Unexpected health status. Check server logs and migrations.",
    };
  } catch (error) {
    return {
      path,
      code,
      elapsed: elapsed(),
      ok: false,
      error: error instanceof Error ? error.message : "Connection failed",
    };
  }
}

export async function checkHealth() {
  const [api, db] = await Promise.all([
    probe("/health", "ok"),
    probe("/health/ready", "ready"),
  ]);
  return { api, db, time: Date.now() };
}

export type Sample = Awaited<ReturnType<typeof checkHealth>>;
