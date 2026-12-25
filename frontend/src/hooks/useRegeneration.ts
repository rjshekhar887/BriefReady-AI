import { useEffect, useRef, useState } from "react";
import { ApiError, regenerateReview } from "../services/api";
import type { Answers, Review } from "../types/review";
import { getUnicodeLength } from "../utils/text";

export function useRegeneration(original: Review | null, onSuccess: (result: Review) => void) {
  const [answers, setAnswers] = useState<Answers>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [summary, setSummary] = useState("");
  const pending = useRef<AbortController | null>(null);
  useEffect(() => {
    setAnswers({});
    setError("");
    setSummary("");
    setBusy(false);
    return () => {
      pending.current?.abort();
      pending.current = null;
    };
  }, [original]);

  function edit(id: string, value: string) {
    setAnswers((current) => ({ ...current, [id]: value }));
    setError("");
    setSummary("");
  }

  async function submit(previous: Review) {
    if (pending.current) return;
    const filled = Object.fromEntries(Object.entries(answers).filter(([, value]) => value !== ""));
    const lengths = Object.values(filled).map(getUnicodeLength);
    if (
      Object.values(filled).some((v) => !v.trim()) ||
      lengths.some((n) => n > 1000) ||
      lengths.length > 50 ||
      lengths.reduce((a, b) => a + b, 0) > 10000
    ) {
      setError("Enter up to 50 nonblank answers, 1,000 characters each and 10,000 in total.");
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError("");
    setSummary("");
    try {
      const result = await regenerateReview(previous, filled, controller.signal);
      if (controller.signal.aborted) return;
      const confirmed = result.requirements.confirmed.filter(
        (r) => !previous.requirements.confirmed.some((old) => old.id === r.id),
      );
      const conflicts = result.assessment.risks.filter((r) => r.status === "conflict").length;
      setSummary(
        [
          `Readiness ${previous.assessment.score ?? "—"} → ${result.assessment.score ?? "—"}`,
          `Deliverables ${previous.deliverables.length} → ${result.deliverables.length}`,
          `${result.questions.length} open · ${conflicts} ${conflicts === 1 ? "conflict" : "conflicts"}`,
          ...(confirmed.length
            ? [`Newly confirmed — ${confirmed.map((r) => r.id).join(", ")}`]
            : []),
        ].join("  ·  "),
      );
      onSuccess(result);
    } catch (caught) {
      if (controller.signal.aborted) return;
      setError(
        caught instanceof ApiError && caught.code === "INVALID_INPUT"
          ? "Check your answers. If the session expired, copy your work and analyze again."
          : "Regeneration failed. Your answers and previous review are safe. Please retry.",
      );
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setBusy(false);
      }
    }
  }

  return { answers, edit, busy, summary, error, submit };
}
