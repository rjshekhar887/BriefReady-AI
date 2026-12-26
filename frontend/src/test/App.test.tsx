import { asReview } from "./reviewFixture";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import fixture from "../../../contracts/fixtures/project-result.json";

function mockSuccess() {
  return vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => asReview(fixture),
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
      json: async () => asReview(fixture),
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
        json: async () => asReview(fixture),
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
      json: async () => asReview(emptyFixture),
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

  it("cancels replacement after deleting a generated deliverable", async () => {
    const user = userEvent.setup();
    const fetchMock = mockSuccess();
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await screen.findByText("Exact original request");
    await user.click(screen.getByRole("tab", { name: "Deliverables" }));
    await user.click(
      screen.getByRole("button", { name: "Remove deliverable 1" }),
    );

    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(
      "unsaved draft edits and deletions",
    );
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(
      screen.queryByRole("checkbox", {
        name: "Mark Build an e-commerce website complete",
      }),
    ).not.toBeInTheDocument();
  });

  it("confirms replacement after deleting a generated deliverable", async () => {
    const user = userEvent.setup();
    let resolveSecond!: (value: unknown) => void;
    const secondResponse = new Promise((resolve) => {
      resolveSecond = resolve;
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => asReview(fixture),
      })
      .mockReturnValueOnce(secondResponse);
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await screen.findByText("Exact original request");
    await user.click(screen.getByRole("tab", { name: "Deliverables" }));
    await user.click(
      screen.getByRole("button", { name: "Remove deliverable 1" }),
    );

    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await user.click(
      screen.getByRole("button", { name: "Analyze new request" }),
    );

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Analyzing the request",
    );
    resolveSecond({
      ok: true,
      status: 200,
      json: async () => asReview(structuredClone(fixture)),
    });
    await waitFor(() =>
      expect(screen.queryByRole("status")).not.toBeInTheDocument(),
    );
    await waitFor(() =>
      expect(
        screen.getByRole("tab", { name: "Requirement analysis" }),
      ).toHaveAttribute("aria-selected", "true"),
    );
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await user.click(screen.getByRole("tab", { name: "Deliverables" }));
    expect(
      await screen.findByRole("checkbox", {
        name: "Mark Build an e-commerce website complete",
      }),
    ).toBeInTheDocument();
  });

  it("preserves deleted draft data when a new analysis fails", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => asReview(fixture),
      })
      .mockRejectedValueOnce(new Error("network"));
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await screen.findByText("Exact original request");
    await user.click(screen.getByRole("tab", { name: "Deliverables" }));
    await user.click(
      screen.getByRole("button", { name: "Remove deliverable 1" }),
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await user.click(
      screen.getByRole("button", { name: "Analyze new request" }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "analysis service could not be reached",
    );
    expect(
      screen.queryByRole("checkbox", {
        name: "Mark Build an e-commerce website complete",
      }),
    ).not.toBeInTheDocument();
  });

  it("requires confirmation before retry replaces unsaved deletions", async () => {
    const user = userEvent.setup();
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => asReview(fixture),
      })
      .mockRejectedValueOnce(new Error("network"));
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await screen.findByText("Exact original request");
    await user.click(screen.getByRole("tab", { name: "Deliverables" }));
    await user.click(
      screen.getByRole("button", { name: "Remove deliverable 1" }),
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await user.click(
      screen.getByRole("button", { name: "Analyze new request" }),
    );
    await screen.findByRole("alert");

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(screen.getByRole("dialog")).toHaveTextContent(
      "Retry the analysis",
    );
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(
      screen.queryByRole("checkbox", {
        name: "Mark Build an e-commerce website complete",
      }),
    ).not.toBeInTheDocument();
  });

  it("resets one section without discarding edits in another", async () => {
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
      screen.getByRole("button", { name: "Remove deliverable 1" }),
    );
    await user.click(screen.getByRole("tab", { name: "Project brief" }));
    const title = screen.getByLabelText("Project title");
    await user.clear(title);
    await user.type(title, "Preserved title");
    await user.click(screen.getByRole("tab", { name: "Deliverables" }));
    await user.click(screen.getByRole("button", { name: "Reset" }));
    await user.click(screen.getByRole("button", { name: "Reset checklist" }));

    await user.click(screen.getByRole("tab", { name: "Project brief" }));
    expect(screen.getByLabelText("Project title")).toHaveValue("Preserved title");
  });

  it("analyzes again without confirmation when the draft is unchanged", async () => {
    const user = userEvent.setup();
    const fetchMock = mockSuccess();
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await screen.findByText("Exact original request");
    await user.click(screen.getByRole("button", { name: "Analyze request" }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("copies current output without deleted deliverables", async () => {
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
    await user.click(screen.getByRole("tab", { name: "Deliverables" }));
    await user.click(
      screen.getByRole("button", { name: "Remove deliverable 1" }),
    );
    await user.click(
      screen.getByRole("button", { name: "Copy complete review" }),
    );

    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        expect.not.stringContaining("- [ ] Build an e-commerce website"),
      ),
    );
  });

  it("changes clarification priority and protects it from replacement", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", mockSuccess());
    render(<App />);

    await user.type(
      screen.getByLabelText("Client project request"),
      fixture.original_request,
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));
    await screen.findByText("Exact original request");
    await user.click(screen.getByRole("tab", { name: "Clarifications" }));
    await user.selectOptions(
      screen.getByLabelText("Priority for Q-001"),
      "low",
    );
    await user.click(screen.getByRole("button", { name: "Analyze request" }));

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByLabelText("Priority for Q-001")).toHaveValue("low");
  });

  it("handles over-limit Unicode input without truncating it", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    const input = screen.getByLabelText("Client project request");
    fireEvent.change(input, { target: { value: "🙂".repeat(10_001) } });
    expect(input).toHaveValue("🙂".repeat(10_001));
    await user.click(screen.getByRole("button", { name: "Analyze request" }));

    expect(screen.getByRole("alert")).toHaveTextContent(
      "at most 10,000 characters",
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

it("retries the exact failed text and disables stale retry after edits", async () => {
  vi.stubEnv("VITE_API_BASE_URL", "http://localhost:8000");
  const user = userEvent.setup();
  const send = vi.fn().mockResolvedValueOnce({
    ok: true, json: async () => asReview(fixture),
  }).mockResolvedValue({
    ok: false, headers: new Headers({"X-Analysis-Calls":"2"}),
    json: async () => ({error:{code:"INVALID_MODEL_OUTPUT",message:"private provider detail", retryable:true}}),
  });
  vi.stubGlobal("fetch",send);
  render(<App />);
  const field = screen.getByLabelText("Client project request");
  fireEvent.change(field,{target:{value:fixture.original_request}});
  await user.click(screen.getByRole("button",{name:"Analyze request"}));
  await screen.findByText("Exact original request");
  const failed = "🎓 Budget ₹2,50,000.\nInclude reports.";
  fireEvent.change(field,{target:{value:failed}});
  await user.click(screen.getByRole("button",{name:"Analyze request"}));
  for(let i=0;i<2;i++){
    expect(await screen.findByRole("alert")).toHaveTextContent("Automatic recovery was unsuccessful");
    expect(screen.queryByText(/private provider/)).toBeNull();
    expect(screen.getByText("Previous successful analysis")).toBeInTheDocument();
    await user.click(screen.getByRole("button",{name:"Retry"}));
  }
  expect(field).toHaveValue(failed);
  expect(send).toHaveBeenCalledTimes(4);
  for(const [,options] of send.mock.calls.slice(1)) expect(JSON.parse(options.body).request_text).toBe(failed);
  fireEvent.change(field,{target:{value:"New scope"}});
  expect(screen.queryByRole("button",{name:"Retry"})).toBeNull();
  await user.click(screen.getByRole("button",{name:"Analyze request"}));
  expect(JSON.parse(send.mock.calls[4][1].body).request_text).toBe("New scope");
});

it.each([true, false])("preserves input and classifies provider and gateway outages (JSON %s)", async (json) => {
  vi.stubEnv("VITE_API_BASE_URL", "http://localhost:8000");
  const ref = "0123456789abcdef01234567";
  const send = vi.fn().mockResolvedValue({
    ok: false, status: 503, headers: new Headers({"X-Request-ID":ref}),
    json: async () => {
      if (!json) throw new SyntaxError("private gateway error");
      return {error:{code:"PROVIDER_UNAVAILABLE", message:"private provider error", retryable:true}};
    },
  });
  vi.stubGlobal("fetch", send);
  render(<App />);
  const field = screen.getByLabelText("Client project request");
  fireEvent.change(field,{target:{value:fixture.original_request}});
  fireEvent.click(screen.getByRole("button",{name:"Analyze request"}));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("temporarily unavailable");
  expect(alert).toHaveTextContent("preserved");
  expect(alert).toHaveTextContent(ref);
  expect(alert).not.toHaveTextContent(/private|conflicting/);
  expect(field).toHaveValue(fixture.original_request);
  expect(screen.getByRole("button",{name:"Retry"})).toBeEnabled();
  expect(send).toHaveBeenCalledTimes(1);
});
