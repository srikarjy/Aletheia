// Pure rules for showing a result. No React here, so they can be unit-tested.

export function sourceUrl(id: string): string | null {
  if (/^\d+$/.test(id)) return `https://pubmed.ncbi.nlm.nih.gov/${id}/`;
  if (/^NCT\d+$/.test(id)) return `https://clinicaltrials.gov/study/${id}`;
  if (/^PPR\d+$/.test(id)) return `https://europepmc.org/article/PPR/${id}`;
  return null;
}

// The ids the answer cites, as recorded in its "conclude" step.
export function citedIds(transcript: { action: string; detail: Record<string, unknown> }[]): Set<string> {
  const ids = transcript.findLast((t) => t.action === "conclude")?.detail.cited_pmids;
  return new Set(Array.isArray(ids) ? ids.map(String) : []);
}

// Demo answers carry made-up ids; linking them would open unrelated real papers.
export function isDemo(conclusion: string): boolean {
  return conclusion.startsWith("[Demo mode");
}

export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | undefined)?.detail;
  if (status === 401) return "Your session expired. Sign in again.";
  if (status === 403) return "You are not allowed to do that.";
  if (status === 422) return "That claim was rejected (empty, too long, or contains hidden characters).";
  if (status === 429) return typeof detail === "string" ? detail : "Run limit reached. Try again later.";
  if (status === 502 || status === 503) return "The service is unavailable right now. Try again shortly.";
  return `Request failed (${status}).`;
}
