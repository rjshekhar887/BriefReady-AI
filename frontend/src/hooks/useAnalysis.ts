import { useCallback, useEffect, useRef, useState } from "react";
import { analyzeRequest, ApiError } from "../services/api";
import type { ProjectResult } from "../types/contracts";

export type AnalysisStatus = "idle" | "loading" | "success" | "error";

export function useAnalysis<T extends ProjectResult = ProjectResult>(
  send: (text: string, signal: AbortSignal, onCalls: (count: number) => void, connecting: (active: boolean) => void) => Promise<T> = (
    text,
    signal,
  ) => analyzeRequest(text, signal) as Promise<T>,
) {
  const [status, setStatus] = useState<AnalysisStatus>("idle");
  const [result, setResult] = useState<T | null>(null);
  const [analyzedRequest, setAnalyzedRequest] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [connecting, setConnecting] = useState(false);
  const [extended, setExtended] = useState(false);
  const [calls, setCalls] = useState(0);
  const controllerRef = useRef<AbortController | null>(null);
  const sequenceRef = useRef(0);
  const lastRequestRef = useRef("");

  const analyze = useCallback(
    async (requestText: string) => {
      if (controllerRef.current && requestText === lastRequestRef.current) return;
      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      const sequence = ++sequenceRef.current;
      lastRequestRef.current = requestText;

      setConnecting(false);
      setExtended(false);
      setCalls(0);
      const timer = window.setTimeout(() => {
        if (sequence === sequenceRef.current) setExtended(true);
      }, 8000);
      setStatus("loading");
      setError(null);

      try {
        const response = await send(requestText, controller.signal, (count) => {
          if (sequence === sequenceRef.current) setCalls(count);
        }, (active) => {
          if (sequence === sequenceRef.current) setConnecting(active);
        });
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
      } finally {
        window.clearTimeout(timer);
        if (controllerRef.current === controller) controllerRef.current = null;
      }
    },
    [send],
  );

  const retry = useCallback(
    (input: string) => {
      if (input && input === lastRequestRef.current) {
        void analyze(lastRequestRef.current);
      }
    },
    [analyze],
  );

  useEffect(() => {
    return () => {
      sequenceRef.current += 1;
      controllerRef.current?.abort();
    };
  }, []);

  return {
    status,
    result,
    analyzedRequest,
    error,
    analyze,
    retry,
    connecting,
    extended,
    calls,
    attempted: lastRequestRef.current,
  };
}
