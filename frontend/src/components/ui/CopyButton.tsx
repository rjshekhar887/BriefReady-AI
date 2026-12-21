import { Check, Clipboard, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { copyToClipboard } from "../../utils/clipboard";

interface CopyButtonProps {
  text: string;
  label: string;
  compact?: boolean;
}

export function CopyButton({
  text,
  label,
  compact = false,
}: CopyButtonProps) {
  const [feedback, setFeedback] = useState<"idle" | "success" | "error">(
    "idle",
  );
  const timeoutRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timeoutRef.current !== null) window.clearTimeout(timeoutRef.current);
    };
  }, []);

  const copy = async () => {
    try {
      await copyToClipboard(text);
      setFeedback("success");
    } catch {
      setFeedback("error");
    }
    if (timeoutRef.current !== null) window.clearTimeout(timeoutRef.current);
    timeoutRef.current = window.setTimeout(() => setFeedback("idle"), 2500);
  };

  return (
    <div className="inline-flex items-center gap-2">
      <button
        type="button"
        onClick={() => void copy()}
        className={
          compact
            ? "inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-semibold text-slate-600 hover:bg-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            : "inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
        }
        aria-label={label}
      >
        {feedback === "success" ? (
          <Check className="h-4 w-4 text-emerald-600" aria-hidden="true" />
        ) : feedback === "error" ? (
          <TriangleAlert
            className="h-4 w-4 text-red-600"
            aria-hidden="true"
          />
        ) : (
          <Clipboard className="h-4 w-4" aria-hidden="true" />
        )}
        {feedback === "success"
          ? "Copied"
          : feedback === "error"
            ? "Copy failed"
            : label}
      </button>
      <span className="sr-only" aria-live="polite">
        {feedback === "success"
          ? `${label} copied`
          : feedback === "error"
            ? `Could not copy ${label}`
            : ""}
      </span>
    </div>
  );
}
