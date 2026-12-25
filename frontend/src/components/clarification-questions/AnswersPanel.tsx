import { RefreshCw } from "lucide-react";
import type { Review } from "../../types/review";
import type { useRegeneration } from "../../hooks/useRegeneration";
import { getUnicodeLength } from "../../utils/text";

export function AnswersPanel({
  result,
  workflow,
  disabled,
  submit,
}: {
  result: Review;
  workflow: ReturnType<typeof useRegeneration>;
  disabled: boolean;
  submit: () => void;
}) {
  const { answers, edit, busy, error } = workflow;
  const changed = result.decisions.some((q) => (answers[q.id] ?? "") !== (q.answer ?? ""));
  if (!result.decisions.length) return null;
  return (
    <section className="mb-8 border-b border-slate-200 pb-6">
      <h2 className="text-xl font-bold">Client answers</h2>
      <p className="my-2 text-sm leading-6 text-slate-600">
        {result.questions.length} unanswered or unresolved. Give one concrete answer per question.
        Name the feature to include or exclude, specify a date or amount, or name the hosting owner
        and platform. Clear a submitted answer and regenerate to reopen it. Draft edits below only
        affect copied questions.
      </p>
      <div className="mt-4 grid items-start gap-4 md:grid-cols-2">
        {result.decisions.map((q) => {
          const value = answers[q.id] ?? "";
          const draft = value !== (q.answer ?? "");
          const count = getUnicodeLength(value);
          return (
            <article
              key={q.id}
              className="min-w-0 rounded-xl border border-slate-200 p-4 focus-within:border-indigo-400 [overflow-wrap:anywhere]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-slate-600">
                <span>
                  {q.id} · {q.priority} priority · {q.requirement_ids.join(", ")}
                </span>
                <span
                  className={`rounded px-2 py-1 capitalize ${draft ? "bg-indigo-50 text-indigo-800" : q.status === "resolved" ? "bg-emerald-50 text-emerald-800" : q.status === "conflict" ? "bg-red-50 text-red-800" : "bg-amber-50 text-amber-900"}`}
                >
                  {draft ? (value ? "Answered · pending" : "Reopen · pending") : q.status}
                </span>
              </div>
              <label
                htmlFor={"answer-" + q.id}
                className="my-3 block text-sm font-semibold leading-6"
              >
                {q.text}
              </label>
              <textarea
                id={"answer-" + q.id}
                aria-label={"Client answer " + q.id}
                rows={3}
                disabled={disabled}
                className="w-full rounded-lg border border-slate-300 bg-slate-50 p-3 text-sm leading-6 focus:bg-white focus:outline-indigo-600"
                placeholder="Record the client’s answer…"
                value={value}
                onChange={(e) => edit(q.id, e.target.value)}
              />
              <div className="flex items-start justify-between gap-3 text-xs leading-5 text-slate-600">
                <span>{draft ? "Regenerate to review this answer." : q.explanation}</span>
                <span className={count > 1000 ? "text-red-700" : ""}>{count}/1000</span>
              </div>
            </article>
          );
        })}
      </div>
      <div className="sticky bottom-0 mt-3 flex flex-wrap items-center gap-3 bg-white py-3">
        <button
          disabled={disabled || !changed}
          onClick={submit}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-3 text-sm font-bold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          <RefreshCw size={16} className={busy ? "animate-spin" : ""} />
          {busy ? "Regenerating…" : "Regenerate brief"}
        </button>
        {error && (
          <p role="alert" className="flex-1 text-sm text-red-800">
            {error}
          </p>
        )}
        {!error && (
          <p className="text-xs text-slate-600">
            Only submitted answers appear in the complete review.
          </p>
        )}
      </div>
    </section>
  );
}
