import {
  AlertCircle,
  ClipboardCheck,
  FileSearch,
  LayoutDashboard,
  LoaderCircle,
  MessageSquareText,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { BriefEditor } from "./components/project-brief/BriefEditor";
import { DeliverablesEditor } from "./components/deliverables/DeliverablesEditor";
import { QuestionsEditor } from "./components/clarification-questions/QuestionsEditor";
import { RequirementWorkspace } from "./components/requirement-analysis/RequirementWorkspace";
import { RequestInput } from "./components/request-input/RequestInput";
import { ConfirmDialog } from "./components/ui/ConfirmDialog";
import { CopyButton } from "./components/ui/CopyButton";
import { useAnalysis } from "./hooks/useAnalysis";
import type { Review } from "./types/review";
import { Readiness } from "./components/Readiness";
import { AnswersPanel } from "./components/clarification-questions/AnswersPanel";
import { analyzeReview } from "./services/api";
import { useRegeneration } from "./hooks/useRegeneration";
import { createProjectDraft, isProjectDraftDirty, type ProjectDraft } from "./types/draft";
import { formatReview } from "./utils/formatters";
import { getUnicodeLength } from "./utils/text";

type TabKey = "analysis" | "brief" | "deliverables" | "questions";

const tabs: Array<{
  key: TabKey;
  label: string;
  icon: typeof FileSearch;
}> = [
  { key: "analysis", label: "Requirement analysis", icon: FileSearch },
  { key: "brief", label: "Project brief", icon: LayoutDashboard },
  { key: "deliverables", label: "Deliverables", icon: ClipboardCheck },
  { key: "questions", label: "Clarifications", icon: MessageSquareText },
];

export default function App() {
  const [input, setInput] = useState("");
  const [inputError, setInputError] = useState<string | null>(null);
  const [generatedResult, setGeneratedResult] = useState<Review | null>(null);
  const [draft, setDraft] = useState<ProjectDraft | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>("analysis");
  const [confirmAction, setConfirmAction] = useState<
    "analyze" | "retry" | "clear" | "regenerate" | null
  >(null);
  const analysis = useAnalysis(analyzeReview);
  const [target, setTarget] = useState<string>();
  const [navigation, setNavigation] = useState(0);
  function display(result: Review) {
    setGeneratedResult(result);
    setDraft(createProjectDraft(result));
    setTarget(undefined);
    setActiveTab("analysis");
    requestAnimationFrame(() => document.getElementById("workspace-heading")?.scrollIntoView?.());
  }
  const workflow = useRegeneration(analysis.result, display);
  const busy = analysis.status === "loading" || workflow.busy;
  const hasAnswers =
    Object.values(workflow.answers).some(Boolean) ||
    generatedResult?.decisions.some((q) => q.answer);
  useEffect(() => {
    if (analysis.result) display(analysis.result);
  }, [analysis.result]);

  const baselineDraft = useMemo(
    () => (generatedResult ? createProjectDraft(generatedResult) : null),
    [generatedResult],
  );
  const draftDirty = draft && baselineDraft ? isProjectDraftDirty(draft, baselineDraft) : false;
  const stale = Boolean(generatedResult) && input !== analysis.analyzedRequest;

  const completeOutput = useMemo(
    () => (generatedResult && draft ? formatReview(generatedResult, draft) : ""),
    [generatedResult, draft],
  );

  const runAnalysis = () => {
    const trimmed = input.trim();
    if (!trimmed) {
      setInputError("Enter a nonblank project request.");
      return;
    }
    if (getUnicodeLength(input) > 10_000) {
      setInputError("The request must be at most 10,000 characters.");
      return;
    }
    if (busy) return;
    if (draftDirty || hasAnswers) {
      setConfirmAction("analyze");
      return;
    }
    setInputError(null);
    void analysis.analyze(input);
  };

  const runRetry = () => {
    if (draftDirty || hasAnswers) {
      setConfirmAction("retry");
      return;
    }
    analysis.retry(input);
  };

  const confirmPendingAction = () => {
    if (confirmAction === "regenerate" && generatedResult) {
      setConfirmAction(null);
      void workflow.submit(generatedResult);
    } else if (confirmAction === "analyze") {
      setConfirmAction(null);
      setInputError(null);
      void analysis.analyze(input);
    } else if (confirmAction === "retry") {
      setConfirmAction(null);
      analysis.retry(input);
    } else if (confirmAction === "clear") {
      setInput("");
      setInputError(null);
      setConfirmAction(null);
    }
  };

  const resetBrief = () => {
    if (!generatedResult) return;
    const fresh = createProjectDraft(generatedResult);
    setDraft((current) =>
      current
        ? {
            ...current,
            title: fresh.title,
            titleEdited: false,
            sections: fresh.sections,
          }
        : current,
    );
  };

  const resetDeliverables = () => {
    if (!generatedResult) return;
    const fresh = createProjectDraft(generatedResult);
    setDraft((current) => (current ? { ...current, deliverables: fresh.deliverables } : current));
  };

  const resetQuestions = () => {
    if (!generatedResult) return;
    const fresh = createProjectDraft(generatedResult);
    setDraft((current) => (current ? { ...current, questions: fresh.questions } : current));
  };

  return (
    <div className="min-h-screen bg-canvas text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <p className="font-bold tracking-tight text-ink">BriefReady AI</p>
              <p className="text-xs text-slate-500">Clarity Before You Build.</p>
            </div>
          </div>
          {generatedResult && draft && (
            <CopyButton text={completeOutput} label={stale || analysis.status !== "success" ? "Copy previous review" : "Copy complete review"} />
          )}
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
        <RequestInput
          value={input}
          onChange={(value) => {
            setInput(value);
            setInputError(null);
          }}
          onAnalyze={runAnalysis}
          onClear={() => {
            if (input) setConfirmAction("clear");
          }}
          loading={analysis.status === "loading"}
          regenerating={workflow.busy}
          error={inputError}
          stale={stale}
        />

        {analysis.status === "loading" && (
          <div
            role="status"
            className="mt-5 flex items-center gap-3 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm font-medium text-indigo-800"
          >
            <LoaderCircle className="h-5 w-5 animate-spin" aria-hidden="true" />
            {analysis.connecting
              ? "Connecting to the analysis service… Startup can take up to a minute."
              : analysis.extended
              ? "Still waiting for the service. Startup or automatic recovery can take a moment. Keep this page open."
              : "Analyzing the request… Waiting for a verified brief."}
          </div>
        )}

        {analysis.status === "success" && !stale && analysis.calls > 1 && (
          <p role="status" className="mt-4 text-sm text-emerald-800">
            Analysis verified after automatic recovery ({analysis.calls} attempts).
          </p>
        )}
        {analysis.status === "error" && input === analysis.attempted && analysis.error && (
          <div
            role="alert"
            className="mt-5 flex flex-col gap-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-900 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex items-start gap-2">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="break-words">
                {analysis.calls > 1 && "Automatic recovery was unsuccessful. "}
                {analysis.error.message}
              </span>
            </div>
            {analysis.error.retryable && (
              <button
                type="button"
                disabled={busy}
                onClick={runRetry}
                className="rounded-md bg-white px-3 py-1.5 text-xs font-bold text-red-800 shadow-sm hover:bg-red-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
              >
                Retry
              </button>
            )}
          </div>
        )}

        {generatedResult && draft && (
          <section className="mt-8" aria-labelledby="workspace-heading">
            <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className="text-sm font-semibold text-indigo-700">
                  {stale || analysis.status !== "success"
                    ? "Previous successful analysis"
                    : "Analysis workspace"}
                </p>
                <h2 id="workspace-heading" className="mt-1 text-2xl font-bold text-ink">
                  Review your project scope
                </h2>
              </div>
              {stale && (
                <p className="rounded-lg bg-amber-100 px-3 py-2 text-xs font-semibold text-amber-900">
                  This result belongs to the previously analyzed request.
                </p>
              )}
            </div>

            {workflow.summary && (
              <p
                role="status"
                className={`mb-4 rounded-xl p-4 text-sm font-semibold ${generatedResult.assessment.blockers ? "bg-amber-50 text-amber-900" : "bg-emerald-50 text-emerald-900"}`}
              >
                {workflow.summary}
              </p>
            )}
            <Readiness
              assessment={generatedResult.assessment}
              navigate={(mode, id) => {
                setNavigation((n) => n + 1);
                setActiveTab(mode);
                setTarget(mode === "analysis" ? id : undefined);
                requestAnimationFrame(() => {
                  const field = document.getElementById(
                    (mode === "analysis" ? "trace-" : "answer-") + id,
                  );
                  field?.focus();
                  field?.scrollIntoView?.({ block: "center" });
                });
              }}
            />
            <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white p-1">
              <div
                role="tablist"
                aria-label="Project output sections"
                className="grid grid-cols-2 gap-1 md:flex md:flex-wrap"
              >
                {tabs.map((tab) => {
                  const Icon = tab.icon;
                  return (
                    <button
                      key={tab.key}
                      role="tab"
                      aria-selected={activeTab === tab.key}
                      onClick={() => setActiveTab(tab.key)}
                      className={`inline-flex items-center justify-center gap-2 rounded-lg px-2 py-2 text-xs font-semibold transition sm:px-3 sm:text-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
                        activeTab === tab.key
                          ? "bg-indigo-600 text-white"
                          : "text-slate-600 hover:bg-slate-100"
                      }`}
                    >
                      <Icon className="h-4 w-4" aria-hidden="true" />
                      {tab.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="mt-5 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-7">
              {activeTab === "analysis" && (
                <RequirementWorkspace
                  key={generatedResult.signature + navigation}
                  result={generatedResult}
                  traces={generatedResult.traces}
                  initial={target}
                  answers={Object.fromEntries(
                    generatedResult.decisions.flatMap((q) =>
                      q.answer ? q.requirement_ids.map((id) => [id, q.answer!]) : [],
                    ),
                  )}
                />
              )}
              {activeTab === "brief" && (
                <BriefEditor
                  draft={draft}
                  onChange={setDraft}
                  onReset={resetBrief}
                  disabled={busy}
                />
              )}
              {activeTab === "deliverables" && (
                <DeliverablesEditor
                  draft={draft}
                  onChange={setDraft}
                  onReset={resetDeliverables}
                  disabled={busy}
                />
              )}
              {activeTab === "questions" && (
                <>
                  <AnswersPanel
                    result={generatedResult}
                    workflow={workflow}
                    disabled={busy}
                    submit={() =>
                      draftDirty
                        ? setConfirmAction("regenerate")
                        : void workflow.submit(generatedResult)
                    }
                  />
                  <QuestionsEditor
                    draft={draft}
                    onChange={setDraft}
                    onReset={resetQuestions}
                    disabled={busy}
                  />
                </>
              )}
            </div>
          </section>
        )}
      </main>

      <ConfirmDialog
        open={confirmAction !== null}
        title={
          confirmAction === "regenerate"
            ? "Replace edited drafts?"
            : confirmAction === "clear"
              ? "Clear the request?"
              : confirmAction === "retry"
                ? "Retry the analysis?"
                : "Analyze a new request?"
        }
        description={
          confirmAction === "regenerate"
            ? "Regeneration replaces manual edits and checklist progress only after success. Your client answers are kept."
            : confirmAction === "clear"
              ? "Your current request text will be removed."
              : confirmAction === "retry"
                ? "Your current unsaved draft edits and deletions, including any client answers, will be replaced only after the retry succeeds."
                : "Your current unsaved draft edits and deletions, including any client answers, will be replaced only after the new analysis succeeds."
        }
        confirmLabel={
          confirmAction === "regenerate"
            ? "Replace drafts"
            : confirmAction === "clear"
              ? "Clear request"
              : confirmAction === "retry"
                ? "Retry analysis"
                : "Analyze new request"
        }
        onConfirm={confirmPendingAction}
        onCancel={() => setConfirmAction(null)}
      />
    </div>
  );
}
