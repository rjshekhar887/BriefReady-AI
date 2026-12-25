import { Copy, RotateCcw } from "lucide-react";
import { useState } from "react";
import type { ProjectDraft } from "../../types/draft";
import { formatQuestions } from "../../utils/formatters";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import { CopyButton } from "../ui/CopyButton";

interface QuestionsEditorProps {
  draft: ProjectDraft;
  onChange: (draft: ProjectDraft) => void;
  onReset: () => void;
  disabled?: boolean;
}

const priorityLabel = {
  high: "High priority",
  medium: "Medium priority",
  low: "Low priority",
} as const;

export function QuestionsEditor({
  draft,
  onChange,
  onReset,
  disabled = false,
}: QuestionsEditorProps) {
  const [resetOpen, setResetOpen] = useState(false);
  const priorities = ["high", "medium", "low"] as const;

  const updateQuestion = (
    index: number,
    changes: Partial<Pick<ProjectDraft["questions"][number], "text" | "priority">>,
  ) => {
    const questions = draft.questions.map((question, itemIndex) =>
      itemIndex === index
        ? { ...question, ...changes, edited: true }
        : question,
    );
    onChange({ ...draft, questions });
  };

  return (
    <section aria-labelledby="questions-heading">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 id="questions-heading" className="text-xl font-bold text-ink">
            Clarification questions
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Prioritized by the analysis. Edit the current draft as needed.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setResetOpen(true)}
            disabled={disabled}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
            Reset
          </button>
          <CopyButton text={formatQuestions(draft)} label="Copy all questions" />
        </div>
      </div>

      {draft.questions.length === 0 ? (
        <div className="mt-6 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-6 text-sm text-slate-600">
          No clarification questions were identified. This does not guarantee that
          every possible requirement is complete.
        </div>
      ) : (
        <div className="mt-6 space-y-7">
          {priorities.map((priority) => {
            const questions = draft.questions.filter(
              (question) => question.priority === priority,
            );
            if (questions.length === 0) return null;
            return (
              <section key={priority} aria-labelledby={`${priority}-questions`}>
                <h3
                  id={`${priority}-questions`}
                  className="mb-3 text-sm font-bold uppercase tracking-wide text-slate-600"
                >
                  {priorityLabel[priority]}
                </h3>
                <div className="space-y-3">
                  {questions.map((question) => {
                    const index = draft.questions.findIndex(
                      (item) => item.id === question.id,
                    );
                    return (
                      <article
                        key={question.id}
                        className="rounded-xl border border-slate-200 bg-white p-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-bold text-slate-500">
                            {question.id}
                          </span>
                          <CopyButton
                            text={`${question.text.trim()}${question.source === "user" ? " [User draft]" : question.edited ? " [Edited draft]" : ""}`}
                            label="Copy question"
                            compact
                          />
                        </div>
                        <textarea
                          value={question.text}
                          disabled={disabled}
                          onChange={(event) =>
                            updateQuestion(index, { text: event.target.value })
                          }
                          rows={2}
                          aria-label={`Question ${question.id}`}
                          className="mt-3 w-full resize-y rounded-lg border border-slate-300 px-3 py-2 text-sm leading-6 text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                        />
                        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                          <p className="text-xs font-medium text-slate-500">
                            {question.source === "user"
                              ? "User draft"
                              : question.edited
                                ? "Edited draft"
                                : "Generated from requirements"}
                          </p>
                          <p className="text-xs text-slate-500">
                            References: {question.requirement_ids.join(", ")}
                          </p>
                          <label className="text-xs font-medium text-slate-600">
                            Priority{" "}
                            <select
                              value={question.priority}
                              disabled={disabled}
                              onChange={(event) =>
                                updateQuestion(index, {
                                  priority: event.target.value as
                                    | "high"
                                    | "medium"
                                    | "low",
                                })
                              }
                              aria-label={`Priority for ${question.id}`}
                              className="ml-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-xs text-slate-800 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                            >
                              <option value="high">High</option>
                              <option value="medium">Medium</option>
                              <option value="low">Low</option>
                            </select>
                          </label>
                        </div>
                      </article>
                    );
                  })}
                </div>
              </section>
            );
          })}
        </div>
      )}

      <ConfirmDialog
        open={resetOpen}
        title="Reset clarification questions?"
        description="This restores the generated questions and removes your edits."
        confirmLabel="Reset questions"
        onConfirm={() => {
          onReset();
          setResetOpen(false);
        }}
        onCancel={() => setResetOpen(false)}
      />
    </section>
  );
}
