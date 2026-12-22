import { beforeEach, describe, expect, it, vi } from "vitest";
import fixture from "../../../contracts/fixtures/project-result.json";
import { analyzeRequest } from "../services/api";

describe("analyzeRequest", () => {
  beforeEach(() => {
    vi.stubEnv("VITE_API_BASE_URL", "http://localhost:8000");
  });

  it("rejects a mismatched original_request", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => fixture,
      }),
    );

    await expect(analyzeRequest("different request")).rejects.toMatchObject({
      code: "INVALID_MODEL_OUTPUT",
    });
  });

  it("rejects input over the Unicode code-point limit before fetching", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    await expect(analyzeRequest("🙂".repeat(10_001))).rejects.toMatchObject({
      code: "INVALID_INPUT",
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("preserves Unicode request text and counts supplementary characters", async () => {
    const requestText = "🙂";
    const unicodeFixture = {
      ...fixture,
      original_request: requestText,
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
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => unicodeFixture,
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(analyzeRequest(requestText)).resolves.toMatchObject({
      original_request: requestText,
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/api/v1/analyze",
      expect.objectContaining({
        body: JSON.stringify({ request_text: requestText }),
      }),
    );
  });

  it("honors canonical error responses and retryability", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 503,
        json: async () => ({
          error: {
            code: "PROVIDER_UNAVAILABLE",
            message: "The provider is temporarily unavailable.",
            retryable: true,
          },
        }),
      }),
    );

    await expect(analyzeRequest("test request")).rejects.toMatchObject({
      code: "PROVIDER_UNAVAILABLE",
      message: "The provider is temporarily unavailable.",
      retryable: true,
    });
  });
});
