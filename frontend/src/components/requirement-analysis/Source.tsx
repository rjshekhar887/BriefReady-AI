import { ChevronLeft, ChevronRight, FileText } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { Requirement } from "../../types/contracts";

export interface Trace {
  requirement_id: string;
  source: "original_request";
  status: "exact" | "missing" | "ambiguous" | "unavailable";
  occurrences: number;
  spans: { start: number; end: number }[];
}

// Recheck the complete quote before using server positions, including overlaps.
export function validTrace(text: string, item: Requirement, trace: Trace) {
  if (
    trace.requirement_id !== item.id ||
    trace.source !== "original_request" ||
    !Array.isArray(trace.spans) ||
    !Number.isInteger(trace.occurrences)
  )
    return false;
  const quote = item.evidence;
  if (!quote) return trace.status === "missing" && trace.occurrences === 0 && !trace.spans.length;
  const first = text.indexOf(quote);
  if (first < 0) return false;
  let count = 1;
  for (let i = text.indexOf(quote, first + 1); i >= 0; i = text.indexOf(quote, i + 1)) count++;
  if (count > 1)
    return trace.status === "ambiguous" && trace.occurrences === count && !trace.spans.length;
  if (trace.status !== "exact" || trace.occurrences !== 1 || !trace.spans.length) return false;
  const chars = Array.from(text);
  let pos = Array.from(text.slice(0, first)).length;
  for (const { start, end } of trace.spans) {
    if (pos !== start || !Number.isInteger(end) || end <= start || end > chars.length) return false;
    pos = end;
  }
  return chars.slice(trace.spans[0].start, pos).join("") === quote;
}

export function Source({ text, item, trace }: { text: string; item?: Requirement; trace?: Trace }) {
  const [index, setIndex] = useState(0);
  const mark = useRef<HTMLElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const valid = item && trace && validTrace(text, item, trace);
  const spans = valid ? trace.spans : [];
  const span = spans[index];
  const chars = Array.from(text);
  useEffect(() => {
    if (!item) return;
    const target = mark.current ?? panel.current;
    target?.scrollIntoView?.({ block: "center" });
    target?.focus({ preventScroll: true });
  }, [index, item]);
  const back = () => document.getElementById("trace-" + item?.id)?.focus();
  return (
    <div
      ref={panel}
      tabIndex={-1}
      className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
    >
      <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-700">
        <FileText className="h-4 w-4" aria-hidden="true" />
        Exact original request
      </h3>
      <div className="mt-3 text-xs leading-5 text-indigo-800" aria-live="polite">
        {!item ? (
          "Select a requirement to trace its source."
        ) : (
          <>
            <button onClick={back} className="mr-2 font-bold underline">
              Back to {item.id}
            </button>
            {!valid ? (
              "Source position unavailable."
            ) : trace.status === "missing" ? (
              "No original evidence."
            ) : trace.status === "ambiguous" ? (
              `Ambiguous · ${trace.occurrences} matches. No location selected.`
            ) : (
              <span className="inline-flex items-center gap-2 align-middle">
                {spans.length > 1 && (
                  <button
                    disabled={!index}
                    aria-label="Previous passage"
                    className="p-2 disabled:opacity-40"
                    onClick={() => setIndex(index - 1)}
                  >
                    <ChevronLeft size={16} />
                  </button>
                )}
                Passage {index + 1} of {spans.length}
                {spans.length > 1 && (
                  <button
                    disabled={index + 1 === spans.length}
                    aria-label="Next passage"
                    className="p-2 disabled:opacity-40"
                    onClick={() => setIndex(index + 1)}
                  >
                    <ChevronRight size={16} />
                  </button>
                )}
              </span>
            )}
          </>
        )}
      </div>
      <pre className="mt-3 max-h-[45vh] overflow-y-auto whitespace-pre-wrap font-sans text-sm leading-7 text-slate-800 [overflow-wrap:anywhere]">
        {!span ? (
          text
        ) : (
          <>
            {chars.slice(0, span.start).join("")}
            <mark
              ref={mark}
              tabIndex={0}
              role="button"
              aria-label={`Return to ${item?.id}`}
              onClick={back}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") {
                  e.preventDefault();
                  back();
                }
              }}
              className="cursor-pointer bg-amber-200 font-semibold underline decoration-amber-700 underline-offset-4"
            >
              {chars.slice(span.start, span.end).join("")}
            </mark>
            {chars.slice(span.end).join("")}
          </>
        )}
      </pre>
    </div>
  );
}
