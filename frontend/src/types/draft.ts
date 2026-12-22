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
        requirement_ids: [...item.requirement_ids],
        source: "generated",
        edited: false,
      })),
    })),
    deliverables: result.deliverables.map((item) => ({
      ...item,
      requirement_ids: [...item.requirement_ids],
      completed: false,
      source: "generated",
      edited: false,
    })),
    questions: result.questions.map((item) => ({
      ...item,
      requirement_ids: [...item.requirement_ids],
      source: "generated",
      edited: false,
    })),
  };
}

function comparableDraft(draft: ProjectDraft) {
  return {
    title: draft.title,
    sections: draft.sections.map((section) => ({
      key: section.key,
      label: section.label,
      items: section.items.map((item) => ({
        text: item.text,
        requirement_ids: item.requirement_ids,
      })),
    })),
    deliverables: draft.deliverables.map((item) => ({
      id: item.id,
      text: item.text,
      requirement_ids: item.requirement_ids,
      completed: item.completed,
    })),
    questions: draft.questions.map((item) => ({
      id: item.id,
      text: item.text,
      priority: item.priority,
      requirement_ids: item.requirement_ids,
    })),
  };
}

export function isProjectDraftDirty(
  draft: ProjectDraft,
  baseline: ProjectDraft,
): boolean {
  return (
    JSON.stringify(comparableDraft(draft)) !==
    JSON.stringify(comparableDraft(baseline))
  );
}
