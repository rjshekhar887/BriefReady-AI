import { act, renderHook } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { useAnalysis } from "../hooks/useAnalysis";
import type { ProjectResult } from "../types/contracts";

it("coalesces repeated clicks and cancels outstanding work on unmount", async () => {
  const send = vi.fn((_text: string, signal: AbortSignal) =>
    new Promise<ProjectResult>((_, reject) => {
      signal.addEventListener("abort", () => reject(new DOMException("Cancelled", "AbortError")));
    }));
  const { result, unmount } = renderHook(() => useAnalysis(send));
  let pending!: Promise<void>;
  act(() => {
    pending = result.current.analyze("Build a site");
    void result.current.analyze("Build a site");
  });
  unmount();
  await pending;
  expect(send).toHaveBeenCalledTimes(1);
  expect(send.mock.calls[0][1].aborted).toBe(true);
});

import { analyzeReview } from "../services/api";

it("waits for startup after a rejected preflight and sends one analysis", async () => {
  vi.useFakeTimers();
  try {
    vi.stubEnv("VITE_API_BASE_URL", "https://example.onrender.com");
    const send = vi.fn()
      .mockRejectedValueOnce(new TypeError("startup"))
      .mockResolvedValueOnce({ok:true, json: async () => ({status:"ready"})})
      .mockResolvedValueOnce({ok:false, status:503, json: async () => { throw new SyntaxError(); }});
    vi.stubGlobal("fetch", send);
    const connecting = vi.fn();
    const check = expect(analyzeReview("example", undefined, undefined, connecting))
      .rejects.toMatchObject({code:"PROVIDER_UNAVAILABLE"});
    await vi.advanceTimersByTimeAsync(3000);
    await check;
    expect(connecting.mock.calls).toEqual([[true],[false]]);
    expect(send.mock.calls.map(([url]) => new URL(url).pathname))
      .toEqual(["/ready", "/ready", "/api/v2/analyze"]);
  } finally {
    vi.useRealTimers();
  }
});

it("does not submit after startup cancellation", async () => {
  vi.stubEnv("VITE_API_BASE_URL", "https://example.onrender.com");
  const send = vi.fn().mockRejectedValue(new TypeError("offline"));
  vi.stubGlobal("fetch", send);
  const controller = new AbortController();
  const pending = analyzeReview("example", controller.signal);
  controller.abort();
  await expect(pending).rejects.toMatchObject({name:"AbortError"});
  expect(send).toHaveBeenCalledTimes(1);
});
