import { ArrowRight, Eraser, Sparkles } from "lucide-react";
import { getUnicodeLength } from "../../utils/text";

const EXAMPLES = [
  {
    label: "E-commerce",
    text:
      "Build a modern e-commerce website with a payment system and admin dashboard. Complete it ASAP.",
  },
  {
    label: "Ambiguous",
    text:
      "We need a mobile app for our business. It should feel modern and be ready soon.",
  },
  {
    label: "Contradictory",
    text:
      "Create a simple website with no login, but users must sign in. It should be delivered in two weeks and also have no deadline.",
  },
];

interface RequestInputProps {
  value: string;
  onChange: (value: string) => void;
  onAnalyze: () => void;
  onClear: () => void;
  loading: boolean;
  error: string | null;
  stale: boolean;
}

export function RequestInput({
  value,
  onChange,
  onAnalyze,
  onClear,
  loading,
  error,
  stale,
}: RequestInputProps) {
  return (
    <section
      aria-labelledby="request-heading"
      className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft sm:p-7"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-2 text-sm font-semibold text-indigo-700">
            <Sparkles className="h-4 w-4" aria-hidden="true" />
            Start with the client request
          </div>
          <h1 id="request-heading" className="mt-2 text-2xl font-bold tracking-tight text-ink sm:text-3xl">
            Turn an informal request into a clear project brief
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            Paste the request as written. BriefReady preserves the source and only
            confirms what the request supports.
          </p>
        </div>
        {stale && (
          <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
            Request changed — analyze again
          </span>
        )}
      </div>

      <form
        className="mt-6"
        onSubmit={(event) => {
          event.preventDefault();
          onAnalyze();
        }}
      >
        <label htmlFor="request-text" className="text-sm font-semibold text-slate-800">
          Client project request
        </label>
        <textarea
          id="request-text"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          rows={8}
          placeholder="Example: Build a modern e-commerce website with a payment system and admin dashboard. Complete it ASAP."
          aria-invalid={Boolean(error)}
          aria-describedby="request-help request-error request-count"
          className="mt-2 w-full resize-y rounded-xl border border-slate-300 bg-slate-50 px-4 py-3 text-base leading-7 text-slate-900 outline-none transition focus:border-indigo-500 focus:bg-white focus:ring-4 focus:ring-indigo-100"
        />
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
          <span id="request-help" className="text-slate-500">
            Up to 10,000 characters. The original text is preserved.
          </span>
          <span id="request-count" className="font-medium text-slate-500">
            {getUnicodeLength(value).toLocaleString()} / 10,000
          </span>
        </div>
        {error && (
          <p id="request-error" role="alert" className="mt-2 text-sm font-medium text-red-700">
            {error}
          </p>
        )}

        <div className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-wrap gap-2" aria-label="Example requests">
            {EXAMPLES.map((example) => (
              <button
                key={example.label}
                type="button"
                onClick={() => onChange(example.text)}
                className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-600 hover:border-indigo-300 hover:text-indigo-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                {example.label}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClear}
              disabled={!value}
              className="inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold text-slate-600 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            >
              <Eraser className="h-4 w-4" aria-hidden="true" />
              Clear
            </button>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
            >
              {loading ? "Analyzing…" : "Analyze request"}
              {!loading && <ArrowRight className="h-4 w-4" aria-hidden="true" />}
            </button>
          </div>
        </div>
      </form>
    </section>
  );
}
