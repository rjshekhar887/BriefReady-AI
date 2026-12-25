import { ArrowRight, ChevronDown, ShieldAlert } from "lucide-react";
import type { Review } from "../types/review";

export function Readiness({
  assessment,
  navigate,
}: {
  assessment: Review["assessment"];
  navigate: (mode: "analysis" | "questions", id: string) => void;
}) {
  const { score, blockers, risks } = assessment;
  const conflicts = risks.filter((r) => r.status === "conflict").length;
  return (
    <details className="group mb-4 rounded-2xl border border-indigo-200 bg-white shadow-sm">
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-4 p-4 sm:px-6">
        <div className="flex h-16 w-16 shrink-0 flex-col items-center justify-center rounded-full border-4 border-indigo-200 bg-indigo-50 text-indigo-900">
          <strong className="text-xl leading-6">{score ?? "—"}</strong>
          <span className="text-xs">/ 100</span>
        </div>
        <div className="flex-1">
          <h3 className="font-bold text-ink">Project readiness</h3>
          <p className="text-sm text-slate-600">
            {risks.length} open {risks.length === 1 ? "risk" : "risks"} · {conflicts}{" "}
            {conflicts === 1 ? "conflict" : "conflicts"}
          </p>
        </div>
        <span
          className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold ${blockers ? "bg-red-50 text-red-800" : "bg-slate-100 text-slate-700"}`}
        >
          <ShieldAlert size={17} /> {blockers} critical {blockers === 1 ? "blocker" : "blockers"}
        </span>
        <span className="flex items-center gap-2 text-sm font-bold text-indigo-700">
          Review risks <ChevronDown className="group-open:rotate-180" size={16} />
        </span>
      </summary>
      <div className="border-t border-slate-100 p-4 sm:p-6">
        {!risks.length && (
          <p className="text-sm">
            No open risks detected. Check the extracted scope with the client before starting.
          </p>
        )}
        <div className="grid gap-3 md:grid-cols-2">
          {risks.map((r) => (
            <article
              key={r.question_id ?? "scope"}
              className="min-w-0 rounded-xl border border-slate-200 p-4 text-sm leading-6 [overflow-wrap:anywhere]"
            >
              <span
                className={`text-xs font-bold uppercase tracking-wide ${r.severity === "critical" ? "text-red-700" : "text-slate-600"}`}
              >
                {r.severity} · {r.status} · weight {r.weight}
              </span>
              <h4 className="my-1 font-bold">{r.title}</h4>
              <p className="text-slate-600">
                {r.explanation} {r.impact}
              </p>
              <div className="my-2 flex flex-wrap gap-2">
                {r.requirement_ids.map((id) => (
                  <button
                    key={id}
                    onClick={() => navigate("analysis", id)}
                    className="rounded bg-slate-100 px-2 text-xs font-semibold leading-7 hover:underline"
                  >
                    {id}
                  </button>
                ))}
              </div>
              <button
                className="flex items-center gap-2 text-left font-semibold text-indigo-700 hover:underline"
                onClick={() =>
                  r.question_id
                    ? navigate("questions", r.question_id)
                    : document.getElementById("request-text")?.focus()
                }
              >
                {r.action} <ArrowRight size={15} className="shrink-0" />
              </button>
            </article>
          ))}
        </div>
        <p className="mt-4 text-xs leading-5 text-slate-600">
          This score measures open decisions. It does not predict project success. Each distinct
          question counts once. Critical blockers and conflicts weigh 16, high priorities 6,
          moderate 3 and minor 1. Score = 2,500 ÷ (25 + {risks.reduce((n, r) => n + r.weight, 0)}{" "}
          total weight), rounded. No extracted requirements means no score. Resolve blockers before
          starting.
        </p>
      </div>
    </details>
  );
}
