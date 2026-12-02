import { describe, expect, it } from "vitest";
import { citedIds, errorMessage, isDemo, sourceUrl } from "../src/lib/result";

describe("result rules", () => {
  it("links each kind of source id and nothing else", () => {
    expect(sourceUrl("123")).toBe("https://pubmed.ncbi.nlm.nih.gov/123/");
    expect(sourceUrl("NCT01")).toBe("https://clinicaltrials.gov/study/NCT01");
    expect(sourceUrl("PPR9")).toBe("https://europepmc.org/article/PPR/PPR9");
    expect(sourceUrl("javascript:alert(1)")).toBeNull();
  });
  it("reads cited ids from the conclude step", () => {
    expect([...citedIds([{ action: "conclude", detail: { cited_pmids: ["1"] } }])]).toEqual(["1"]);
    expect(citedIds([]).size).toBe(0);
  });
  it("shows the server's limit message", () => {
    expect(errorMessage(429, { detail: "You have reached today's run limit." })).toContain("today");
  });
  it("detects demo answers", () => {
    expect(isDemo("[Demo mode: placeholder] x")).toBe(true);
  });
});
