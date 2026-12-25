import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useAnalysis } from "../hooks/useAnalysis";
import fixture from "../../../contracts/fixtures/project-result.json";

function Harness() {
  const analysis = useAnalysis();
  return (
    <>
      <button type="button" onClick={() => void analysis.analyze("first")}>
        First request
      </button>
      <button type="button" onClick={() => void analysis.analyze("second")}>
        Second request
      </button>
      <span>{analysis.status}</span>
      <span>{analysis.result?.original_request}</span>
    </>
  );
}

describe("useAnalysis", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_API_BASE_URL", "http://localhost:8000");
  });

  it("does not allow a stale response to override a newer analysis", async () => {
    const user = userEvent.setup();
    let resolveFirst!: (value: unknown) => void;
    const firstResponse = new Promise((resolve) => {
      resolveFirst = resolve;
    });
    const secondFixture = {
      ...fixture,
      original_request: "second",
      requirements: {
        confirmed: [],
        unclear: [],
        missing: [],
      },
      brief: {
        ...fixture.brief,
        sections: fixture.brief.sections.map((section) => ({
          ...section,
          items: [],
        })),
      },
      deliverables: [],
      questions: [],
    };
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(() => firstResponse)
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => secondFixture,
      });
    vi.stubGlobal("fetch", fetchMock);
    render(<Harness />);

    await user.click(screen.getByRole("button", { name: "First request" }));
    await user.click(screen.getByRole("button", { name: "First request" }));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Second request" }));
    expect(await screen.findByText("second")).toBeInTheDocument();

    resolveFirst({
      ok: true,
      status: 200,
      json: async () => fixture,
    });
    await waitFor(() =>
      expect(screen.getByText("second")).toBeInTheDocument(),
    );
  });
});
