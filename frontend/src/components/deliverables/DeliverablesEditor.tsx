import { Plus, RotateCcw, Trash2 } from "lucide-react";
import { useState } from "react";
import type { ProjectDraft } from "../../types/draft";
import { formatDeliverables } from "../../utils/formatters";
import { createUserId } from "../../utils/userIds";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import { CopyButton } from "../ui/CopyButton";

interface DeliverablesEditorProps {
  draft: ProjectDraft;
  onChange: (draft: ProjectDraft) => void;
  onReset: () => void;
  disabled?: boolean;
}

export function DeliverablesEditor({
  draft,
  onChange,
  onReset,
  disabled = false,
}: DeliverablesEditorProps) {
  const [resetOpen, setResetOpen] = useState(false);
  const completeCount = draft.deliverables.filter((item) => item.completed).length;

  const update = (index: number, changes: Partial<ProjectDraft["deliverables"][number]>) => {
    const deliverables = draft.deliverables.map((item, itemIndex) =>
      itemIndex === index ? { ...item, ...changes, edited: true } : item,
    );
    onChange({ ...draft, deliverables });
  };

  const add = () => {
    onChange({
      ...draft,
      deliverables: [
        ...draft.deliverables,
        {
          id: createUserId("USER-DEL"),
          text: "New user-authored deliverable",
          requirement_ids: [],
          completed: false,
          source: "user",
          edited: false,
        },
      ],
    });
  };

  return (
    <section aria-labelledby="deliverables-heading">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 id="deliverables-heading" className="text-xl font-bold text-ink">
            Deliverables checklist
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            {completeCount} of {draft.deliverables.length} complete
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
          <CopyButton
            text={formatDeliverables(draft)}
            label="Copy deliverables"
          />
        </div>
      </div>

      {draft.deliverables.length === 0 ? (
        <div className="mt-6 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-6 text-sm text-slate-600">
          No actionable confirmed deliverables were identified.
        </div>
      ) : (
        <div className="mt-6 space-y-3">
          {draft.deliverables.map((item, index) => (
            <div
              key={item.id}
              className="flex items-start gap-3 rounded-xl border border-slate-200 bg-white p-4"
            >
              <input
                type="checkbox"
                checked={item.completed}
                disabled={disabled}
                onChange={(event) =>
                  update(index, { completed: event.target.checked })
                }
                aria-label={`Mark ${item.text} complete`}
                className="mt-2 h-5 w-5 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              <div className="min-w-0 flex-1">
                <input
                  value={item.text}
                  disabled={disabled}
                  onChange={(event) => update(index, { text: event.target.value })}
                  aria-label={`Deliverable ${index + 1}`}
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                />
                <p className="mt-2 text-xs font-medium text-slate-500">
                  {item.source === "user"
                    ? "User draft — not AI-confirmed"
                    : item.edited
                      ? "Edited draft"
                      : "Generated from requirements"}
                </p>
              </div>
              <button
                type="button"
                onClick={() =>
                  onChange({
                    ...draft,
                    deliverables: draft.deliverables.filter(
                      (_, itemIndex) => itemIndex !== index,
                    ),
                  })
                }
                disabled={disabled}
                className="rounded-md p-2 text-slate-500 hover:bg-red-50 hover:text-red-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
                aria-label={`Remove deliverable ${index + 1}`}
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>
      )}

      <button
        type="button"
        onClick={add}
        disabled={disabled}
        className="mt-4 inline-flex items-center gap-2 rounded-lg border border-dashed border-indigo-300 px-4 py-2 text-sm font-semibold text-indigo-700 hover:bg-indigo-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
      >
        <Plus className="h-4 w-4" aria-hidden="true" />
        Add user-authored deliverable
      </button>

      <ConfirmDialog
        open={resetOpen}
        title="Reset deliverables?"
        description="This restores the generated checklist and removes your edits."
        confirmLabel="Reset checklist"
        onConfirm={() => {
          onReset();
          setResetOpen(false);
        }}
        onCancel={() => setResetOpen(false)}
      />
    </section>
  );
}
