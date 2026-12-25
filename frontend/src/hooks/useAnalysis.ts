import { useCallback, useEffect, useRef, useState } from "react";
import { analyzeRequest, ApiError } from "../services/api";
import type { ProjectResult } from "../types/contracts";

export type AnalysisStatus = "idle" | "loading" | "success" | "error";

export function useAnalysis<T extends ProjectResult = ProjectResult>(
  send: (text: string, signal: AbortSignal) => Promise<T> = analyzeRequest as (
    text: string,
    signal: AbortSignal,
  ) => Promise<T>,
) {
  const [status, setStatus] = useState<AnalysisStatus>("idle");
  const [result, setResult] = useState<T | null>(null);
  const [analyzedRequest, setAnalyzedRequest] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const sequenceRef = useRef(0);
  const lastRequestRef = useRef("");

  const analyze = useCallback(
    async (requestText: string) => {
      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      const sequence = ++sequenceRef.current;
      lastRequestRef.current = requestText;

      setStatus("loading");
      setError(null);

      try {
        const response = await send(requestText, controller.signal);
        if (sequence !== sequenceRef.current || controller.signal.aborted) {
          return;
        }
        setResult(response);
        setAnalyzedRequest(requestText);
        setStatus("success");
      } catch (caught) {
        if (
          sequence !== sequenceRef.current ||
          controller.signal.aborted ||
          (caught instanceof DOMException && caught.name === "AbortError")
        ) {
          return;
        }
        setError(
          caught instanceof ApiError
            ? caught
            : new ApiError("INTERNAL_ERROR", "An unexpected frontend error occurred.", false),
        );
        setStatus("error");
      }
    },
    [send],
  );

  const retry = useCallback(() => {
    if (lastRequestRef.current) {
      void analyze(lastRequestRef.current);
    }
  }, [analyze]);

  useEffect(() => {
    return () => {
      sequenceRef.current += 1;
      controllerRef.current?.abort();
    };
  }, []);

  return { status, result, analyzedRequest, error, analyze, retry };
}
