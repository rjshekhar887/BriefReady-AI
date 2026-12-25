import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { analyzeReview } from "../services/api";
import { Source, validTrace, type Trace } from "../components/requirement-analysis/Source";
import { asReview } from "./reviewFixture";
import fixture from "../../../contracts/fixtures/project-result.json";
import type { Requirement } from "../types/contracts";

const item: Requirement = {
  id: "REQ-1",
  text: "Choose",
  category: "scope",
  kind: "decision",
  reason: "Two options",
  evidence: "One.\r\nTwo.",
};
const trace: Trace = {
  source: "original_request",
  requirement_id: item.id,
  status: "exact",
  occurrences: 1,
  spans: [
    { start: 2, end: 8 },
    { start: 8, end: 12 },
  ],
};

describe("original source", () => {
  it("moves between Unicode passages without changing surrounding text", () => {
    const text = "🙂 One.\r\nTwo. End";
    const { container } = render(<Source item={item} trace={trace} text={text} />);
    expect(container.querySelector("mark")?.textContent).toBe("One.\r\n");
    fireEvent.click(screen.getByLabelText("Next passage"));
    expect(container.querySelector("mark")?.textContent).toBe("Two.");
    expect(container.querySelector("pre")?.textContent).toBe(text);
    expect(validTrace(text, item, { ...trace, spans: [{ start: 3, end: 12 }] })).toBe(false);
  });
  it("does not pick the first overlapping match", () => {
    const { container } = render(
      <Source
        item={{ ...item, evidence: "aa" }}
        text="aaa"
        trace={{ ...trace, status: "ambiguous", occurrences: 2, spans: [] }}
      />,
    );
    expect(container.querySelector("mark")).toBeNull();
    expect(screen.getByText(/Ambiguous/)).toBeVisible();
  });
});

const first = asReview(fixture);
const ok = (payload: unknown) => ({ ok: true, json: async () => payload });
async function open() {
  vi.stubEnv("VITE_API_BASE_URL", "https://test.invalid");
  const fetch = vi.fn().mockResolvedValueOnce(ok(first));
  vi.stubGlobal("fetch", fetch);
  render(<App />);
  fireEvent.change(screen.getByLabelText("Client project request"), {
    target: { value: fixture.original_request },
  });
  fireEvent.click(screen.getByText("Analyze request"));
  fireEvent.click(await screen.findByText("Review risks"));
  fireEvent.click(screen.getByRole("button", { name: first.questions[0].text }));
  const field = await screen.findByLabelText("Client answer Q-001");
  await waitFor(() => expect(field).toHaveFocus());
  return { fetch, field };
}

describe("review regeneration", () => {
  it("validates input, blocks duplicates and preserves answers on a failed request", async () => {
    const { fetch, field } = await open();
    fireEvent.change(field, { target: { value: "  " } });
    fireEvent.click(screen.getByText("Regenerate brief"));
    expect(screen.getByRole("alert")).toHaveTextContent("nonblank");
    expect(fetch).toHaveBeenCalledTimes(1);
    let fail!: () => void;
    fetch.mockImplementationOnce(
      () =>
        new Promise((_, reject) => {
          fail = () => reject(Error());
        }),
    );
    fireEvent.change(field, { target: { value: "Use blue" } });
    fireEvent.click(screen.getByText("Regenerate brief"));
    expect(screen.getByText("Regenerating…")).toBeDisabled();
    expect(field).toBeDisabled();
    fail();
    expect(await screen.findByRole("alert")).toHaveTextContent("Regeneration failed");
    expect(field).toHaveValue("Use blue");
    expect(fetch).toHaveBeenCalledTimes(2);
  });
  it("protects user edits and rejects a mismatched response", async () => {
    const { fetch, field } = await open();
    fireEvent.change(screen.getByLabelText("Question Q-001"), {
      target: { value: "Edited question" },
    });
    fireEvent.change(field, { target: { value: "Blue" } });
    fireEvent.click(screen.getByText("Regenerate brief"));
    expect(screen.getByRole("dialog")).toHaveTextContent("manual edits");
    fetch.mockResolvedValueOnce(ok({ ...first, signature: "b".repeat(64) }));
    fireEvent.click(screen.getByText("Replace drafts"));
    await screen.findByRole("alert");
    expect(field).toHaveValue("Blue");
    expect(screen.getByLabelText("Question Q-001")).toHaveValue("Edited question");
  });
  it("updates classifications, answer evidence, score and original trace together", async () => {
    const { fetch, field } = await open();
    const updated = structuredClone(first);
    const decision = updated.decisions[0];
    const requirement = updated.requirements.unclear[0];
    updated.base = first.base;
    updated.requirements.unclear.shift();
    updated.requirements.confirmed.push({
      ...requirement,
      text: "Use blue",
      reason: "Client decision",
    });
    updated.questions.shift();
    Object.assign(decision, { answer: "Use blue", status: "resolved" });
    updated.assessment.risks.shift();
    updated.assessment.score = 37;
    fetch.mockResolvedValueOnce(ok(updated));
    fireEvent.change(field, { target: { value: "Use blue" } });
    fireEvent.click(screen.getByText("Regenerate brief"));
    await screen.findByText(/Readiness 34 → 37/);
    expect(screen.getByText("Client answer")).toBeVisible();
    fireEvent.click(screen.getByText("Trace source · REQ-004"));
    expect(document.querySelector("mark")?.textContent).toBe("modern");
    expect(document.querySelector("pre")?.textContent).toBe(fixture.original_request);
    expect(JSON.parse(fetch.mock.calls[1][1].body).answers).toEqual([
      { question_id: "Q-001", answer: "Use blue" },
    ]);
  });
});

it("rejects omitted risks, changed classifications and inflated scores", async () => {
  vi.stubEnv("VITE_API_BASE_URL", "https://test.invalid");
  for (const change of [
    (data: typeof first) => {
      data.assessment.risks.pop();
    },
    (data: typeof first) => {
      data.assessment.score = 100;
    },
    (data: typeof first) => {
      data.requirements.unclear[0].text = "Injected decision";
    },
  ]) {
    const data = structuredClone(first);
    data.base = first.base;
    change(data);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(ok(data)));
    await expect(analyzeReview(fixture.original_request)).rejects.toMatchObject({
      code: "INVALID_MODEL_OUTPUT",
    });
  }
});

it("verifies the count of overlapping Unicode quotations", () => {
  const overlap = { ...trace, spans: [], occurrences: 3, status: "ambiguous" as const };
  const repeated = { ...item, evidence: "🙂🙂" };
  expect(validTrace("🙂🙂🙂🙂", repeated, overlap)).toBe(true);
  expect(validTrace("🙂🙂🙂🙂", repeated, { ...overlap, occurrences: 2 })).toBe(false);
});

it("matches server rounding when the raw score is 62.5", async () => {
  vi.stubEnv("VITE_API_BASE_URL", "https://test.invalid");
  const data = structuredClone(first);
  data.assessment.score = 62;
  data.assessment.risks.forEach((risk, i) => {
    const weight = [6, 3, 1, 1, 1, 1, 1, 1][i];
    risk.weight = weight;
    risk.severity = weight === 6 ? "high" : weight === 3 ? "moderate" : "minor";
  });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(ok(data)));
  expect((await analyzeReview(fixture.original_request)).assessment.score).toBe(62);
});
