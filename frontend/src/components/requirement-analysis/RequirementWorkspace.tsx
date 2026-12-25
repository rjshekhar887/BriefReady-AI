import { useState } from "react";
import { Source, type Trace } from "./Source";
import { CheckCircle2, CircleHelp, FileText, Info, TriangleAlert } from "lucide-react";
import type { ProjectResult, Requirement, RequirementGroups } from "../../types/contracts";

type GroupKey = keyof RequirementGroups;

const GROUP_META = {
  confirmed: {
    label: "Confirmed",
    icon: CheckCircle2,
    styles: "border-emerald-200 bg-emerald-50 text-emerald-800",
    badge: "bg-emerald-100 text-emerald-800",
  },
  unclear: {
    label: "Unclear",
    icon: CircleHelp,
    styles: "border-amber-200 bg-amber-50 text-amber-900",
    badge: "bg-amber-100 text-amber-900",
  },
  missing: {
    label: "Missing",
    icon: TriangleAlert,
    styles: "border-red-200 bg-red-50 text-red-900",
    badge: "bg-red-100 text-red-900",
  },
} as const;

interface Selection {
  answers?: Record<string, string>;
  selected?: string;
  select: (id: string) => void;
}

function RequirementCard({
  selection,
  requirement,
  group,
}: {
  selection: Selection;
  requirement: Requirement;
  group: GroupKey;
}) {
  const meta = GROUP_META[group];
  return (
    <article
      className={`rounded-xl border bg-white p-4 [overflow-wrap:anywhere] ${selection.selected === requirement.id ? "border-indigo-600 ring-2 ring-indigo-100" : "border-slate-200"}`}
    >
      <button
        id={"trace-" + requirement.id}
        aria-pressed={selection.selected === requirement.id}
        onClick={() => selection.select(requirement.id)}
        className="mb-2 block w-full rounded-lg py-2 text-left text-sm font-semibold text-indigo-700 hover:bg-indigo-50"
      >
        {selection.selected === requirement.id ? "Selected" : "Trace source"} · {requirement.id}
      </button>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium capitalize text-slate-600">
              {requirement.category}
            </span>
            <span className="text-xs capitalize text-slate-500">{requirement.kind}</span>
          </div>
          <p className="mt-2 text-sm font-semibold leading-6 text-slate-900">{requirement.text}</p>
        </div>
        <span className={`rounded-full px-2 py-1 text-xs font-semibold ${meta.badge}`}>
          {meta.label}
        </span>
      </div>

      <div className="mt-3 rounded-lg bg-slate-50 p-3">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-600">
          <FileText className="h-3.5 w-3.5" aria-hidden="true" />
          Source evidence
        </div>
        {requirement.evidence ? (
          <p className="mt-1.5 whitespace-pre-wrap break-words text-sm leading-6 text-slate-800">
            “{requirement.evidence}”
          </p>
        ) : (
          <p className="mt-1.5 text-sm text-slate-600">
            Decision was not specified in the request.
          </p>
        )}
      </div>
      {selection.answers?.[requirement.id] && (
        <p className="mt-3 whitespace-pre-wrap rounded-lg bg-indigo-50 p-3 text-sm text-indigo-900">
          <strong>Client answer</strong> · {selection.answers[requirement.id]}
        </p>
      )}
      <div className="mt-3 flex gap-2 text-sm leading-6 text-slate-600">
        <Info className="mt-1 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
        <p>
          <span className="font-semibold text-slate-700">Classification reason:</span>{" "}
          {requirement.reason}
        </p>
      </div>
    </article>
  );
}

function RequirementGroup({
  selection,
  group,
  items,
}: {
  group: GroupKey;
  selection: Selection;
  items: Requirement[];
}) {
  const meta = GROUP_META[group];
  const Icon = meta.icon;

  return (
    <section aria-labelledby={`${group}-heading`} className="min-w-0">
      <div className="mb-3 flex items-center justify-between">
        <h3 id={`${group}-heading`} className="flex items-center gap-2 text-lg font-bold text-ink">
          <Icon className="h-5 w-5" aria-hidden="true" />
          {meta.label}
        </h3>
        <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${meta.badge}`}>
          {items.length}
        </span>
      </div>
      {items.length === 0 ? (
        <div className={`rounded-xl border border-dashed p-5 text-sm ${meta.styles}`}>
          No {meta.label.toLowerCase()} requirements were identified.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((requirement) => (
            <RequirementCard
              selection={selection}
              key={requirement.id}
              requirement={requirement}
              group={group}
            />
          ))}
        </div>
      )}
    </section>
  );
}

export function RequirementWorkspace({
  result,
  traces = [],
  initial,
  answers,
}: {
  result: ProjectResult;
  traces?: Trace[];
  initial?: string;
  answers?: Record<string, string>;
}) {
  const [selected, select] = useState(initial);
  const [count, setCount] = useState(0);
  function choose(id: string) {
    select(id);
    setCount((n) => n + 1);
  }
  const item = Object.values(result.requirements)
    .flat()
    .find((r: Requirement) => r.id === selected);

  const counts = {
    confirmed: result.requirements.confirmed.length,
    unclear: result.requirements.unclear.length,
    missing: result.requirements.missing.length,
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,0.78fr)_minmax(0,1.22fr)]">
      <aside className="min-w-0 lg:sticky lg:top-6 lg:self-start">
        <Source
          key={count}
          text={result.original_request}
          item={item}
          trace={traces.find((t) => t.requirement_id === selected)}
        />
        <div className="mt-4 grid grid-cols-3 gap-2">
          {(["confirmed", "unclear", "missing"] as const).map((key) => (
            <div
              key={key}
              className={`rounded-xl border p-3 text-center ${GROUP_META[key].styles}`}
            >
              <div className="text-xl font-bold">{counts[key]}</div>
              <div className="text-xs font-semibold capitalize">{key}</div>
            </div>
          ))}
        </div>
      </aside>

      <div className="min-w-0 space-y-8">
        {(["confirmed", "unclear", "missing"] as const).map((group) => (
          <RequirementGroup
            selection={{ selected, select: choose, answers }}
            key={group}
            group={group}
            items={result.requirements[group]}
          />
        ))}
      </div>
    </div>
  );
}
