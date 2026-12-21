import type {
  BriefSection,
  ClarificationQuestion,
  Deliverable,
  ProjectResult,
  SectionKey,
} from "./contracts";

export type DraftSource = "generated" | "user";

export interface DraftBriefItem {
  text: string;
  requirement_ids: string[];
  source: DraftSource;
  edited: boolean;
}

export interface DraftBriefSection extends Omit<BriefSection, "items"> {
  items: DraftBriefItem[];
}

export interface DraftDeliverable extends Omit<Deliverable, "requirement_ids"> {
  requirement_ids: string[];
  completed: boolean;
  source: DraftSource;
  edited: boolean;
}

export interface DraftQuestion extends ClarificationQuestion {
  source: DraftSource;
  edited: boolean;
}

export interface ProjectDraft {
  title: string;
  titleEdited: boolean;
  sections: DraftBriefSection[];
  deliverables: DraftDeliverable[];
  questions: DraftQuestion[];
}

export const SECTION_ORDER: SectionKey[] = [
  "objective",
  "scope",
  "features",
  "design",
  "technical",
  "content",
  "responsibilities",
  "constraints",
  "exclusions",
  "timeline",
  "budget",
  "deployment",
  "acceptance",
  "other",
];

export function createProjectDraft(result: ProjectResult): ProjectDraft {
  return {
    title: result.brief.title,
    titleEdited: false,
    sections: result.brief.sections.map((section) => ({
      ...section,
      items: section.items.map((item) => ({
        ...item,
        source: "generated",
        edited: false,
      })),
    })),
    deliverables: result.deliverables.map((item) => ({
      ...item,
      completed: false,
      source: "generated",
      edited: false,
    })),
    questions: result.questions.map((item) => ({
      ...item,
      source: "generated",
      edited: false,
    })),
  };
}

export function isProjectDraftDirty(draft: ProjectDraft): boolean {
  return (
    draft.titleEdited ||
    draft.sections.some((section) =>
      section.items.some((item) => item.source === "user" || item.edited),
    ) ||
    draft.deliverables.some(
      (item) =>
        item.source === "user" || item.edited || item.completed,
    ) ||
    draft.questions.some(
      (item) => item.source === "user" || item.edited,
    )
  );
}
