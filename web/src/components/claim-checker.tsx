"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, type DebateResult, type Job } from "@/lib/api";
import { citedIds, errorMessage, isDemo, sourceUrl } from "@/lib/result";
import { useMe } from "./session";

const MAX_CLAIM = 500;
const EXAMPLES = [
  "BRCA1 mutations increase pancreatic cancer risk",
  "Vitamin C supplementation prevents the common cold",
];

async function submitClaim(claim: string): Promise<Job> {
  const { data, error, response } = await api.POST("/debate/async", { body: { claim, async_mode: true, multi_agent: false } });
  if (!data) throw new Error(errorMessage(response.status, error));
  return data;
}

export function ClaimChecker() {
  const { data: me } = useMe();
  const [claim, setClaim] = useState("");
  const submit = useMutation({ mutationFn: submitClaim });
  // A cached answer comes back already completed and has no stored job to poll.
  const cached = submit.data?.status === "completed" ? submit.data : undefined;
  const jobId = cached ? undefined : submit.data?.job_id;

  const job = useQuery<Job>({
    queryKey: ["job", jobId],
    enabled: !!jobId,
    queryFn: async () => {
      const { data, error, response } = await api.GET("/debate/jobs/{job_id}", { params: { path: { job_id: jobId! } } });
      if (!data) throw new Error(errorMessage(response.status, error));
      return data;
    },
    refetchInterval: (q) => (["completed", "failed"].includes(q.state.data?.status ?? "") ? false : 2000),
  });

  if (me && !me.signedIn) {
    return <p className="text-sm">Sign in to check a claim.</p>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2 text-xs">
        {EXAMPLES.map((example) => (
          <button key={example} type="button" onClick={() => setClaim(example)} className="rounded-full border px-3 py-1">
            {example}
          </button>
        ))}
      </div>

      <form
        className="space-y-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (claim.trim()) submit.mutate(claim.trim());
        }}
      >
        <label htmlFor="claim" className="block text-sm font-medium">Scientific claim</label>
        <textarea
          id="claim"
          value={claim}
          onChange={(e) => setClaim(e.target.value)}
          maxLength={MAX_CLAIM}
          rows={3}
          className="w-full rounded border p-2 text-sm dark:bg-gray-900"
          placeholder="e.g. Vitamin D supplementation reduces the risk of COVID-19 infection"
        />
        <div className="flex items-center justify-between text-xs">
          <span>{claim.length}/{MAX_CLAIM}</span>
          <button
            type="submit"
            disabled={!claim.trim() || submit.isPending}
            className="rounded bg-black px-3 py-1.5 text-white disabled:opacity-40 dark:bg-white dark:text-black"
          >
            {submit.isPending ? "Submitting…" : "Check claim"}
          </button>
        </div>
      </form>

      {submit.error && <p role="alert" className="text-sm text-red-600">{submit.error.message}</p>}
      {job.error && <p role="alert" className="text-sm text-red-600">{job.error.message}</p>}
      {(cached ?? job.data) && <JobView job={(cached ?? job.data)!} />}
    </div>
  );
}

function JobView({ job }: { job: Job }) {
  if (job.status === "failed") return <p role="alert" className="text-sm text-red-600">Run failed: {job.error ?? "unknown error"}</p>;
  if (job.status !== "completed" || !job.result) return <p role="status" className="text-sm">Searching the literature and weighing the evidence…</p>;
  return <Result r={job.result} />;
}

const VERDICT_STYLE: Record<string, string> = {
  supported: "bg-green-100 text-green-900",
  refuted: "bg-red-100 text-red-900",
  unresolved: "bg-amber-100 text-amber-900",
};

function Result({ r }: { r: DebateResult }) {
  const cited = citedIds(r.transcript);
  const demo = isDemo(r.conclusion);
  const sources = [...r.sources].sort((a, b) => Number(cited.has(b.paper_id)) - Number(cited.has(a.paper_id)));
  const noEvidence = r.sources.length === 0;
  return (
    <section className="space-y-3 rounded border p-4 text-sm">
      <div className="flex items-baseline gap-3">
        <span className={`rounded px-2 py-1 font-semibold ${VERDICT_STYLE[r.verdict] ?? ""}`}>
          {noEvidence ? "Not enough evidence" : r.verdict}
        </span>
        {!noEvidence && <span>model confidence {(r.confidence * 100).toFixed(0)}%</span>}
      </div>
      {/* Model output is rendered as plain text; React escapes it, and we never use dangerouslySetInnerHTML. */}
      <p className="whitespace-pre-line">{r.conclusion}</p>
      <p className="text-xs opacity-70">{r.confidence_rationale}</p>
      {!noEvidence && (
        <div className="space-y-2">
          <h2 className="font-semibold">Sources ({cited.size} cited of {sources.length} retrieved)</h2>
          <ul className="space-y-1">
            {sources.map((s) => {
              const url = demo ? null : sourceUrl(s.paper_id);
              return (
                <li key={s.paper_id}>
                  {url ? (
                    <a href={url} target="_blank" rel="noopener noreferrer" className="underline">{s.title}</a>
                  ) : (
                    <span>{s.title}</span>
                  )}
                  <span className="text-xs opacity-70"> {s.paper_id}{cited.has(s.paper_id) ? " · cited" : ""}</span>
                  {s.retracted && <strong className="text-red-600"> RETRACTED</strong>}
                  {s.concern && <strong className="text-amber-600"> Expression of concern</strong>}
                  {s.retrieval_id && !demo && <div className="text-xs opacity-60">Biolab record {s.retrieval_id}</div>}
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {r.biolab_claim_id && <p className="text-xs opacity-70">Audit trail: Biolab claim {r.biolab_claim_id}</p>}
      <p className="text-xs opacity-70">Research tool, not medical advice. Open the sources and check them.</p>
    </section>
  );
}
