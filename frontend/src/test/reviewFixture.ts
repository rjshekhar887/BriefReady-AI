import fixture from "../../../contracts/fixtures/project-result.json";

export function asReview({ original_request, ...project }: typeof fixture) {
  const { requirements, questions } = project;
  return {
    ...project,
    base: { original_request, requirements },
    signature: "a".repeat(64),
    decisions: questions.map((q) => ({
      ...q,
      source: "client_answer",
      status: "unanswered",
      explanation: "Awaiting answer",
      answer: null,
      conflict_ids: [],
    })),
    traces: Object.values(requirements)
      .flat()
      .map((r) => {
        const start = original_request.indexOf(r.evidence ?? "");
        return {
          requirement_id: r.id,
          source: "original_request",
          status: r.evidence ? "exact" : "missing",
          occurrences: r.evidence ? 1 : 0,
          spans: r.evidence ? [{ start, end: start + r.evidence.length }] : [],
        };
      }),
    assessment: {
      score: questions.length ? Math.round(2500 / (25 + 6 * questions.length)) : null,
      blockers: 0,
      risks: questions.map((q) => ({
        question_id: q.id,
        requirement_ids: q.requirement_ids,
        action: q.text,
        title: "Open decision",
        status: "open",
        severity: "high",
        weight: 6,
        impact: "Scope needs confirmation.",
        explanation: "Missing detail.",
      })),
    },
  };
}
