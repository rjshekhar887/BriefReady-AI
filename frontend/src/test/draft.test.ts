import { describe, expect, it } from "vitest";
import fixture from "../../../contracts/fixtures/project-result.json";
import type { ProjectResult } from "../types/contracts";
import {
  createProjectDraft,
  isProjectDraftDirty,
  type ProjectDraft,
} from "../types/draft";

const result = fixture as unknown as ProjectResult;

function draftForTest(): ProjectDraft {
  return createProjectDraft(result);
}

describe("project draft dirty-state detection", () => {
  it("returns false for an unchanged generated draft", () => {
    const draft = draftForTest();
    expect(isProjectDraftDirty(draft, createProjectDraft(result))).toBe(false);
  });

  it("detects deleting a generated deliverable", () => {
    const draft = draftForTest();
    draft.deliverables = draft.deliverables.slice(1);
    expect(isProjectDraftDirty(draft, createProjectDraft(result))).toBe(true);
  });

  it("detects deleting all deliverables", () => {
    const draft = draftForTest();
    draft.deliverables = [];
    expect(isProjectDraftDirty(draft, createProjectDraft(result))).toBe(true);
  });

  it("detects deleting a generated brief item", () => {
    const draft = draftForTest();
    draft.sections = draft.sections.map((section) =>
      section.key === "features"
        ? { ...section, items: section.items.slice(1) }
        : section,
    );
    expect(isProjectDraftDirty(draft, createProjectDraft(result))).toBe(true);
  });

  it("detects removing every item from a brief section", () => {
    const draft = draftForTest();
    draft.sections = draft.sections.map((section) =>
      section.key === "features" ? { ...section, items: [] } : section,
    );
    expect(isProjectDraftDirty(draft, createProjectDraft(result))).toBe(true);
  });

  it("detects title edits, user brief items and user deliverables", () => {
    const baseline = createProjectDraft(result);
    const draft = draftForTest();
    draft.title = "Reviewed title";
    draft.sections[1].items.push({
      text: "User-authored brief item",
      requirement_ids: [],
      source: "user",
      edited: false,
    });
    draft.deliverables.push({
      id: "USER-DEL-1",
      text: "User-authored deliverable",
      requirement_ids: [],
      completed: false,
      source: "user",
      edited: false,
    });
    expect(isProjectDraftDirty(draft, baseline)).toBe(true);
  });

  it("detects checklist completion and question edits and priority changes", () => {
    const baseline = createProjectDraft(result);
    const draft = draftForTest();
    draft.deliverables[0].completed = true;
    draft.questions[0].text = "Edited question";
    draft.questions[0].priority = "low";
    expect(isProjectDraftDirty(draft, baseline)).toBe(true);
  });

  it("detects reordering meaningful draft items", () => {
    const draft = draftForTest();
    draft.deliverables = [...draft.deliverables].reverse();
    expect(isProjectDraftDirty(draft, createProjectDraft(result))).toBe(true);
  });

  it("reflects a fully restored original draft", () => {
    const draft = draftForTest();
    draft.title = "Edited title";
    draft.deliverables[0].completed = true;
    expect(isProjectDraftDirty(draft, createProjectDraft(result))).toBe(true);

    const baseline = createProjectDraft(result);
    draft.title = baseline.title;
    draft.deliverables = baseline.deliverables;
    expect(isProjectDraftDirty(draft, baseline)).toBe(false);
  });

  it("does not mutate the original ProjectResult", () => {
    const original = structuredClone(result);
    const draft = createProjectDraft(result);
    draft.title = "Changed";
    draft.sections[1].items[0].text = "Changed";
    draft.deliverables[0].requirement_ids.push("REQ-999");
    draft.questions[0].requirement_ids.push("REQ-999");

    expect(result).toEqual(original);
  });
});
