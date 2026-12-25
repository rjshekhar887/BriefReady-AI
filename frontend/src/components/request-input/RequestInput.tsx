import {
  ArrowRight,
  Eraser,
  ScanText,
  MessagesSquare,
  ListChecks,
  GraduationCap,
  ShoppingCart,
  CircleHelp,
  GitCompareArrows,
} from "lucide-react";
import { getUnicodeLength } from "../../utils/text";

const EXAMPLES = [
  {
    label: "College events",
    icon: GraduationCap,
    text: "Build a modern college event management website using React and FastAPI with PostgreSQL.\n\nStudents should be able to register for events, view schedules, and receive confirmation emails.\n\nAdministrators should be able to manage events and export participant lists.\n\nOur maximum budget is ₹50,000, and the project must be delivered by January 30, 2027. We will provide the college logo and event information.\n\nDo not include online payments, live video streaming, or native mobile applications.\n\nWe might need QR-based attendance tracking, but that has not been finalized.",
  },
  {
    label: "E-commerce",
    icon: ShoppingCart,
    text: "Build a modern e-commerce website with a payment system and admin dashboard. Complete it ASAP.",
  },
  {
    label: "Ambiguous",
    icon: CircleHelp,
    text: "We need a mobile app for our business. It should feel modern and be ready soon.",
  },
  {
    label: "Contradictory",
    icon: GitCompareArrows,
    text: "Create a simple website with no login, but users must sign in. It should be delivered in two weeks and also have no deadline.",
  },
];

interface RequestInputProps {
  value: string;
  onChange: (value: string) => void;
  onAnalyze: () => void;
  onClear: () => void;
  loading: boolean;
  regenerating: boolean;
  error: string | null;
  stale: boolean;
}

export function RequestInput({
  value,
  onChange,
  onAnalyze,
  onClear,
  loading,
  regenerating,
  error,
  stale,
}: RequestInputProps) {
  return (
    <section aria-labelledby="request-heading" className="mx-auto max-w-5xl">
      <div className="mb-7 text-center sm:mt-5">
        <h1 id="request-heading" className="text-3xl font-bold tracking-tight text-ink sm:text-4xl">
          Turn a client request into a <span className="text-indigo-600">clear brief</span>
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-sm leading-6 text-slate-600 sm:text-base">
          Paste the original message to see what’s confirmed, what’s missing and what to ask next.
        </p>
        {stale && (
          <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-800">
            Request changed — analyze again
          </span>
        )}
      </div>

      <form
        className="rounded-2xl border border-slate-200 bg-white p-5 shadow-soft sm:p-7"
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
          rows={7}
          placeholder="Example: Build a modern e-commerce website with a payment system and admin dashboard. Complete it ASAP."
          aria-invalid={Boolean(error)}
          aria-describedby="request-help request-error request-count"
          className="mt-2 w-full resize-y rounded-xl border border-slate-300 bg-slate-50 px-4 py-3 text-base leading-7 text-slate-900 placeholder:text-slate-500 outline-none transition focus:border-indigo-500 focus:bg-white focus:ring-4 focus:ring-indigo-100"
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

        <div className="mt-5 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap gap-2" aria-label="Example requests">
            {EXAMPLES.map((example) => (
              <button
                key={example.label}
                type="button"
                onClick={() => onChange(example.text)}
                className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-600 hover:border-indigo-300 hover:text-indigo-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
              >
                <example.icon size={15} aria-hidden="true" />
                {example.label}
              </button>
            ))}
          </div>
          <div className="flex items-center justify-end gap-2">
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
              disabled={loading || regenerating}
              className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2"
            >
              {loading ? "Analyzing…" : "Analyze request"}
              {!loading && <ArrowRight className="h-4 w-4" aria-hidden="true" />}
            </button>
          </div>
        </div>
      </form>
      <div className="mt-8 grid gap-5 px-3 sm:grid-cols-3 sm:gap-8">
        {(
          [
            [
              ScanText,
              "Trace evidence",
              "Jump from a requirement to its exact wording in the request.",
            ],
            [
              ListChecks,
              "Check readiness",
              "See which decisions block the work and why they matter.",
            ],
            [
              MessagesSquare,
              "Refine the brief",
              "Record client answers and update the brief and checklist.",
            ],
          ] as const
        ).map(([Icon, title, description]) => (
          <div key={String(title)} className="flex items-start gap-3">
            <div className="rounded-xl border border-indigo-100 bg-indigo-50 p-2 text-indigo-700">
              <Icon size={20} aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-sm font-bold text-ink">{String(title)}</h2>
              <p className="mt-1 text-sm leading-5 text-slate-600">{String(description)}</p>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
