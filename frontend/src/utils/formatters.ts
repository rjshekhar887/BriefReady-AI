import type { ProjectResult } from "../types/contracts";
import type { ProjectDraft } from "../types/draft";

function draftLabel(source: "generated" | "user", edited: boolean): string {
  if (source === "user") return " [User draft]";
  if (edited) return " [Edited draft]";
  return "";
}

export function formatBrief(draft: ProjectDraft): string {
  const sections = draft.sections
    .map((section) => {
      const items = section.items
        .filter((item) => item.text.trim())
        .map(
          (item) =>
            `- ${item.text.trim()}${draftLabel(item.source, item.edited)}`,
        )
        .join("\n");
      return `## ${section.label}\n${items || "- To be confirmed"}`;
    })
    .join("\n\n");

  return `# ${draft.title.trim() || "Project Brief"}\n\n${sections}`;
}

export function formatDeliverables(draft: ProjectDraft): string {
  if (draft.deliverables.length === 0) {
    return "No actionable confirmed deliverables were identified.";
  }

  return draft.deliverables
    .map(
      (item) =>
        `- [${item.completed ? "x" : " "}] ${item.text.trim()}${draftLabel(
          item.source,
          item.edited,
        )}`,
    )
    .join("\n");
}

export function formatQuestions(draft: ProjectDraft): string {
  if (draft.questions.length === 0) {
    return "No clarification questions were identified.";
  }

  const order = ["high", "medium", "low"] as const;
  return order
    .map((priority) => {
      const items = draft.questions.filter(
        (question) => question.priority === priority,
      );
      if (items.length === 0) return "";
      return `## ${priority[0].toUpperCase()}${priority.slice(1)} priority\n${items
        .map(
          (question) =>
            `- ${question.text.trim()}${draftLabel(
              question.source,
              question.edited,
            )}`,
        )
        .join("\n")}`;
    })
    .filter(Boolean)
    .join("\n\n");
}

export function formatCompleteOutput(
  result: ProjectResult,
  draft: ProjectDraft,
): string {
  return [
    "# Original request",
    result.original_request,
    "",
    formatBrief(draft),
    "",
    "# Deliverables",
    formatDeliverables(draft),
    "",
    "# Clarification questions",
    formatQuestions(draft),
  ].join("\n");
}
