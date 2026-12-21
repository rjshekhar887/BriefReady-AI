import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import fixture from "../../../contracts/fixtures/project-result.json";

function mockSuccess() {
  return vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => fixture,
  });
}

describe("BriefReady AI frontend", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_API_BASE_URL", "http://localhost:8000");
  });

  it("prevents blank submissions and preserves input after an error", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn().mockRejectedValue(new Error("network"));
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Enter a nonblank project request.",
    );

    const textarea = screen.getByLabelText("Client project request");
    await user.type(textarea, "A real client request");
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "analysis service could not be reached",
    );
    expect(textarea).toHaveValue("A real client request");
  });

  it("populates example requests without creating fake analysis", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", vi.fn());
    render(<App />);

    await user.click(screen.getByRole("button", { name: "E-commerce" }));
    expect(screen.getByLabelText("Client project request")).toHaveValue(
      "Build a modern e-commerce website with a payment system and admin dashboard. Complete it ASAP.",
    );
    expect(screen.queryByText("Exact original request")).not.toBeInTheDocument();
  });

  it("renders all requirement categories, exact evidence and missing evidence", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", mockSuccess());
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));

    expect(await screen.findByText("Exact original request")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Confirmed" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Unclear" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Missing" })).toBeInTheDocument();
    expect(screen.getByText("“e-commerce website”")).toBeInTheDocument();
    expect(
      screen.getAllByText("Decision was not specified in the request.").length,
    ).toBeGreaterThan(0);
  });

  it("shows loading and disables duplicate submission", async () => {
    const user = userEvent.setup();
    let resolveFetch!: (value: unknown) => void;
    const pending = new Promise((resolve) => {
      resolveFetch = resolve;
    });
    vi.stubGlobal("fetch", vi.fn().mockReturnValue(pending));
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));

    expect(screen.getByRole("button", { name: "Analyzing…" })).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Analyzing the request",
    );
    resolveFetch({
      ok: true,
      status: 200,
      json: async () => fixture,
    });
  });

  it("retries a failed network request", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockRejectedValueOnce(new Error("network"))
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => fixture,
      });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await screen.findByRole("alert");
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Exact original request")).toBeInTheDocument();
  });

  it("copies current edited brief and confirms reset", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });
    vi.stubGlobal("fetch", mockSuccess());
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await screen.findByText("Exact original request");
    await user.click(screen.getByRole("tab", { name: "Project brief" }));

    const title = screen.getByLabelText("Project title");
    await user.clear(title);
    await user.type(title, "Reviewed project brief");
    await user.click(screen.getByRole("button", { name: "Copy brief" }));
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        expect.stringContaining("Reviewed project brief"),
      ),
    );

    await user.click(screen.getByRole("button", { name: "Reset draft" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Reset brief" }));
    expect(screen.getByLabelText("Project title")).toHaveValue("Project Brief");
  });

  it("updates checklist completion and question text", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", mockSuccess());
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await screen.findByText("Exact original request");

    await user.click(screen.getByRole("tab", { name: "Deliverables" }));
    await user.click(
      screen.getByRole("checkbox", {
        name: "Mark Build an e-commerce website complete",
      }),
    );
    expect(screen.getByText("1 of 3 complete")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Clarifications" }));
    const question = screen.getByLabelText("Question Q-001");
    await user.clear(question);
    await user.type(question, "Which visual reference should we use?");
    expect(question).toHaveValue("Which visual reference should we use?");
  });

  it("renders meaningful empty states for empty analysis groups", async () => {
    const user = userEvent.setup();
    const emptyFixture = {
      ...fixture,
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
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => emptyFixture,
    }));
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));

    expect(
      await screen.findByText("No confirmed requirements were identified."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("No unclear requirements were identified."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("No missing requirements were identified."),
    ).toBeInTheDocument();
  });

  it("shows setup error without fake responses when API configuration is missing", async () => {
    const user = userEvent.setup();
    vi.stubEnv("VITE_API_BASE_URL", "");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "VITE_API_BASE_URL",
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
