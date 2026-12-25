import { Plus, RotateCcw, Trash2 } from "lucide-react";
import { useState } from "react";
import type { ProjectDraft } from "../../types/draft";
import { createUserId } from "../../utils/userIds";
import { formatBrief } from "../../utils/formatters";
import { ConfirmDialog } from "../ui/ConfirmDialog";
import { CopyButton } from "../ui/CopyButton";

interface BriefEditorProps {
  draft: ProjectDraft;
  onChange: (draft: ProjectDraft) => void;
  onReset: () => void;
  disabled?: boolean;
}

export function BriefEditor({
  draft,
  onChange,
  onReset,
  disabled = false,
}: BriefEditorProps) {
  const [resetOpen, setResetOpen] = useState(false);

  const updateItem = (
    sectionIndex: number,
    itemIndex: number,
    text: string,
  ) => {
    const sections = draft.sections.map((section, index) =>
      index === sectionIndex
        ? {
            ...section,
            items: section.items.map((item, itemPosition) =>
              itemPosition === itemIndex
                ? { ...item, text, edited: true }
                : item,
            ),
          }
        : section,
    );
    onChange({ ...draft, sections });
  };

  const addItem = (sectionIndex: number) => {
    const sections = draft.sections.map((section, index) =>
      index === sectionIndex
        ? {
            ...section,
            items: [
              ...section.items,
              {
                text: "New user-authored brief item",
                requirement_ids: [],
                source: "user" as const,
                edited: false,
              },
            ],
          }
        : section,
    );
    onChange({ ...draft, sections });
  };

  const removeItem = (sectionIndex: number, itemIndex: number) => {
    const sections = draft.sections.map((section, index) =>
      index === sectionIndex
        ? {
            ...section,
            items: section.items.filter(
              (_, itemPosition) => itemPosition !== itemIndex,
            ),
          }
        : section,
    );
    onChange({ ...draft, sections });
  };

  return (
    <section aria-labelledby="brief-heading">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 id="brief-heading" className="text-xl font-bold text-ink">
            Editable project brief
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Generated facts remain separate from your draft edits.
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
            Reset draft
          </button>
          <CopyButton text={formatBrief(draft)} label="Copy brief" />
        </div>
      </div>

      <div className="mt-6 rounded-xl border border-slate-200 bg-slate-50 p-4">
        <label htmlFor="brief-title" className="text-sm font-semibold text-slate-800">
          Project title
        </label>
        <input
          id="brief-title"
          value={draft.title}
          disabled={disabled}
          onChange={(event) =>
            onChange({
              ...draft,
              title: event.target.value,
              titleEdited: true,
            })
          }
          className="mt-2 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-base font-semibold text-slate-900 outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-100"
        />
        {draft.titleEdited && (
          <p className="mt-2 text-xs font-medium text-indigo-700">
            Edited user draft
          </p>
        )}
      </div>

      <div className="mt-6 grid gap-4 xl:grid-cols-2">
        {draft.sections.map((section, sectionIndex) => (
          <article
            key={section.key}
            className="rounded-xl border border-slate-200 bg-white p-4"
          >
            <div className="flex items-center justify-between gap-3">
              <h3 className="font-bold text-ink">{section.label}</h3>
              <button
                type="button"
                onClick={() => addItem(sectionIndex)}
                disabled={disabled}
                className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Add item
              </button>
            </div>

            {section.items.length === 0 ? (
              <p className="mt-3 rounded-lg border border-dashed border-slate-200 p-3 text-sm text-slate-500">
                To be confirmed
              </p>
            ) : (
              <div className="mt-3 space-y-3">
                {section.items.map((item, itemIndex) => (
                  <div key={`${section.key}-${itemIndex}`} className="rounded-lg bg-slate-50 p-3">
                    <textarea
                      value={item.text}
                      disabled={disabled}
                      onChange={(event) =>
                        updateItem(sectionIndex, itemIndex, event.target.value)
                      }
                      rows={2}
                      aria-label={`${section.label} item ${itemIndex + 1}`}
                      className="w-full resize-y rounded-md border border-slate-300 bg-white px-3 py-2 text-sm leading-6 text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                    />
                    <div className="mt-2 flex items-center justify-between gap-2">
                      <span className="text-xs font-medium text-slate-500">
                        {item.source === "user"
                          ? "User draft"
                          : item.edited
                            ? "Edited draft"
                            : "Generated from requirements"}
                      </span>
                      <button
                        type="button"
                        onClick={() => removeItem(sectionIndex, itemIndex)}
                        disabled={disabled}
                        className="rounded-md p-1.5 text-slate-500 hover:bg-red-50 hover:text-red-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
                        aria-label={`Remove ${section.label} item ${itemIndex + 1}`}
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </article>
        ))}
      </div>

      <ConfirmDialog
        open={resetOpen}
        title="Reset the project brief?"
        description="This restores the generated draft and removes your brief edits."
        confirmLabel="Reset brief"
        onConfirm={() => {
          onReset();
          setResetOpen(false);
        }}
        onCancel={() => setResetOpen(false)}
      />
    </section>
  );
}
