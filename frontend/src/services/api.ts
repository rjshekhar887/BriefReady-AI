import type { Answers, Review } from "../types/review";
import { validTrace } from "../components/requirement-analysis/Source";
import type {
  ErrorCode,
  ErrorResponse,
  ProjectResult,
  Requirement,
  RequirementCategory,
  RequirementKind,
  SectionKey,
} from "../types/contracts";
import { getUnicodeLength } from "../utils/text";

// Leave room for the deployed server's shared extraction deadline and a cold start.
const DEFAULT_TIMEOUT_MS = 90_000;

const categories: RequirementCategory[] = [
  "scope",
  "objective",
  "functionality",
  "design",
  "technical",
  "content",
  "responsibility",
  "timeline",
  "budget",
  "constraint",
  "acceptance",
  "deployment",
  "other",
];
const kinds: RequirementKind[] = ["deliverable", "constraint", "exclusion", "decision", "context"];
const sectionKeys: SectionKey[] = [
  "objective",
  "scope",
  "features",
  "design",
  "technical",
  "content",
  "responsibilities",
  "constraints",
  "exclusions",
  "timeline",
  "budget",
  "deployment",
  "acceptance",
  "other",
];

export class ApiError extends Error {
  readonly code: ErrorCode;
  readonly retryable: boolean;

  constructor(code: ErrorCode, message: string, retryable: boolean) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.retryable = retryable;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function hasExactKeys(value: Record<string, unknown>, keys: string[]): boolean {
  const actual = Object.keys(value).sort();
  return (
    actual.length === keys.length && actual.every((key, index) => key === [...keys].sort()[index])
  );
}

function isNonblank(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every(isNonblank) && new Set(value).size === value.length;
}

function isRequirement(value: unknown): value is Requirement {
  if (
    !isRecord(value) ||
    !hasExactKeys(value, ["id", "category", "kind", "text", "evidence", "reason"])
  ) {
    return false;
  }
  return (
    isNonblank(value.id) &&
    categories.includes(value.category as RequirementCategory) &&
    kinds.includes(value.kind as RequirementKind) &&
    isNonblank(value.text) &&
    (value.evidence === null || isNonblank(value.evidence)) &&
    isNonblank(value.reason)
  );
}

function isErrorResponse(value: unknown): value is ErrorResponse {
  if (!isRecord(value) || !hasExactKeys(value, ["error"]) || !isRecord(value.error)) {
    return false;
  }
  const error = value.error;
  return (
    hasExactKeys(error, ["code", "message", "retryable"]) &&
    [
      "INVALID_INPUT",
      "PROVIDER_NOT_CONFIGURED",
      "PROVIDER_TIMEOUT",
      "PROVIDER_UNAVAILABLE",
      "INVALID_MODEL_OUTPUT",
      "INTERNAL_ERROR",
    ].includes(error.code as string) &&
    isNonblank(error.message) &&
    typeof error.retryable === "boolean"
  );
}

function isProjectResult(value: unknown, answered = new Set<string>()): value is ProjectResult {
  if (
    !isRecord(value) ||
    !hasExactKeys(value, [
      "original_request",
      "requirements",
      "brief",
      "deliverables",
      "questions",
    ]) ||
    !isNonblank(value.original_request) ||
    getUnicodeLength(value.original_request) > 10_000 ||
    !isRecord(value.requirements) ||
    !hasExactKeys(value.requirements, ["confirmed", "unclear", "missing"]) ||
    !Array.isArray(value.requirements.confirmed) ||
    !Array.isArray(value.requirements.unclear) ||
    !Array.isArray(value.requirements.missing) ||
    !value.requirements.confirmed.every(isRequirement) ||
    !value.requirements.unclear.every(isRequirement) ||
    !value.requirements.missing.every(isRequirement) ||
    !isRecord(value.brief) ||
    !hasExactKeys(value.brief, ["title", "sections"]) ||
    !isNonblank(value.brief.title) ||
    !Array.isArray(value.brief.sections) ||
    value.brief.sections.length !== 14 ||
    !Array.isArray(value.deliverables) ||
    !Array.isArray(value.questions)
  ) {
    return false;
  }

  const requirements = [
    ...value.requirements.confirmed,
    ...value.requirements.unclear,
    ...value.requirements.missing,
  ];
  const requirementIds = requirements.map((item) => item.id);
  if (new Set(requirementIds).size !== requirementIds.length) return false;

  for (const requirement of requirements) {
    if (requirement.evidence !== null && !value.original_request.includes(requirement.evidence)) {
      return false;
    }
  }

  const confirmed = value.requirements.confirmed;
  const unclear = value.requirements.unclear;
  const missing = value.requirements.missing;
  for (const requirement of confirmed) {
    if (requirement.evidence === null && !answered.has(requirement.id)) return false;
  }
  for (const requirement of unclear) {
    if (requirement.evidence === null) return false;
  }
  for (const requirement of missing) {
    if (requirement.evidence !== null) return false;
  }

  const sectionKeysSeen = value.brief.sections.map((section) => {
    if (
      !isRecord(section) ||
      !hasExactKeys(section, ["key", "label", "items"]) ||
      !sectionKeys.includes(section.key as SectionKey) ||
      !isNonblank(section.label) ||
      !Array.isArray(section.items)
    ) {
      return null;
    }
    for (const item of section.items) {
      if (
        !isRecord(item) ||
        !hasExactKeys(item, ["text", "requirement_ids"]) ||
        !isNonblank(item.text) ||
        !isStringArray(item.requirement_ids) ||
        item.requirement_ids.length === 0 ||
        item.requirement_ids.some((id) => !confirmed.some((requirement) => requirement.id === id))
      ) {
        return null;
      }
    }
    return section.key;
  });
  if (
    sectionKeysSeen.some((key) => key === null) ||
    sectionKeysSeen.join(",") !== sectionKeys.join(",")
  ) {
    return false;
  }

  const deliverableIds = new Set<string>();
  for (const item of value.deliverables) {
    if (
      !isRecord(item) ||
      !hasExactKeys(item, ["id", "text", "requirement_ids"]) ||
      !isNonblank(item.id) ||
      !isNonblank(item.text) ||
      !isStringArray(item.requirement_ids) ||
      item.requirement_ids.length === 0 ||
      item.requirement_ids.some(
        (id) =>
          !confirmed.some(
            (requirement) => requirement.id === id && requirement.kind === "deliverable",
          ),
      ) ||
      deliverableIds.has(item.id)
    ) {
      return false;
    }
    deliverableIds.add(item.id);
  }

  const questionIds = new Set<string>();
  const unresolvedIds = [...unclear, ...missing].map((item) => item.id);
  for (const item of value.questions) {
    if (
      !isRecord(item) ||
      !hasExactKeys(item, ["id", "text", "priority", "requirement_ids"]) ||
      !isNonblank(item.id) ||
      !isNonblank(item.text) ||
      !["high", "medium", "low"].includes(item.priority as string) ||
      !isStringArray(item.requirement_ids) ||
      item.requirement_ids.length === 0 ||
      item.requirement_ids.some((id) => !unresolvedIds.includes(id)) ||
      questionIds.has(item.id)
    ) {
      return false;
    }
    questionIds.add(item.id);
  }

  return true;
}

function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim();
  if (!configured) {
    // Only the public site may default to production. Previews need an explicit API.
    if (globalThis.location?.origin === "https://brief-ready-ai-eight.vercel.app") {
      return "https://briefready-api-hkxg.onrender.com";
    }
    throw new ApiError(
      "PROVIDER_NOT_CONFIGURED",
      "Frontend API configuration is missing. Set VITE_API_BASE_URL.",
      false,
    );
  }

  return configured.replace(/\/+$/, "");
}

function getApiTimeoutMs(): number {
  const configured = import.meta.env.VITE_API_TIMEOUT_MS?.trim();
  if (!configured) return DEFAULT_TIMEOUT_MS;
  const parsed = Number(configured);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : DEFAULT_TIMEOUT_MS;
}

export async function analyzeRequest(
  requestText: string,
  externalSignal?: AbortSignal,
  timeoutMs?: number,
): Promise<ProjectResult> {
  if (!isNonblank(requestText)) {
    throw new ApiError("INVALID_INPUT", "Enter a nonblank project request.", false);
  }
  if (getUnicodeLength(requestText) > 10_000) {
    throw new ApiError("INVALID_INPUT", "The request must be at most 10,000 characters.", false);
  }
  const payload = await post(
    "/api/v1/analyze",
    { request_text: requestText },
    externalSignal,
    timeoutMs,
  );
  if (!isProjectResult(payload)) {
    throw new ApiError(
      "INVALID_MODEL_OUTPUT",
      "The server returned a response that does not match the project contract.",
      true,
    );
  }
  if (payload.original_request !== requestText) {
    throw new ApiError(
      "INVALID_MODEL_OUTPUT",
      "The server returned analysis for a different request.",
      true,
    );
  }
  return payload;
}

async function post(
  path: string,
  body: unknown,
  externalSignal?: AbortSignal,
  timeoutMs?: number,
  onCalls?: (count: number) => void,
) {
  if (externalSignal?.aborted) throw new DOMException("Request aborted", "AbortError");
  const baseUrl = getApiBaseUrl();
  const effectiveTimeoutMs = timeoutMs ?? getApiTimeoutMs();
  const controller = new AbortController();
  let timedOut = false;
  const timeout = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, effectiveTimeoutMs);

  const abortFromCaller = () => controller.abort();
  externalSignal?.addEventListener("abort", abortFromCaller);

  try {
    const response = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });

    const calls = Number(response.headers?.get("X-Analysis-Calls"));
    if (calls > 0 && Number.isInteger(calls)) onCalls?.(calls);
    const id = response.headers?.get("X-Request-ID");
    const reference = id && /^[a-f0-9]{24}$/.test(id) ? " Reference " + id : "";
    const unavailable =
      "The analysis service is temporarily unavailable. Your request has been preserved. Please try again shortly.";
    const serviceFailure = path === "/api/v2/analyze" &&
      [429, 502, 503, 504].includes(response.status);
    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      if (serviceFailure) throw new ApiError("PROVIDER_UNAVAILABLE", unavailable + reference, true);
      throw new ApiError("INVALID_MODEL_OUTPUT", "The server returned an invalid response.", true);
    }

    if (!response.ok) {
      if (isErrorResponse(payload)) {
        const { code, message, retryable } = payload.error;
        if (path === "/api/v2/analyze") {
          const guidance: Partial<Record<ErrorCode, string>> = {
            INVALID_MODEL_OUTPUT:
              "We couldn’t verify the analysis against your request. Retry, or clarify any conflicting instructions.",
            PROVIDER_TIMEOUT: "The analysis timed out. Your request is saved here. Please retry.",
            PROVIDER_UNAVAILABLE: unavailable,
          };
          throw new ApiError(code, (guidance[code] ?? message) + reference, retryable);
        }
        throw new ApiError(code, message, retryable);
      }
      if (serviceFailure) throw new ApiError("PROVIDER_UNAVAILABLE", unavailable + reference, true);
      throw new ApiError("INTERNAL_ERROR", "The server returned an unexpected error.", false);
    }

    return payload;
  } catch (error) {
    if (externalSignal?.aborted) {
      throw new DOMException("Request aborted", "AbortError");
    }
    if (timedOut) {
      throw new ApiError("PROVIDER_TIMEOUT", "The analysis took too long. Your request is still here. Please try again.", true);
    }
    if (error instanceof ApiError) throw error;
    throw new ApiError("PROVIDER_UNAVAILABLE", "The analysis service could not be reached. Your request is still here. Please try again.", true);
  } finally {
    window.clearTimeout(timeout);
    externalSignal?.removeEventListener("abort", abortFromCaller);
  }
}

function validateReview(
  payload: unknown,
  text: string,
  answers: Answers,
  previous?: Review,
): Review {
  const invalid = new ApiError(
    "INVALID_MODEL_OUTPUT",
    "Review validation failed. Your previous draft is unchanged.",
    true,
  );
  try {
    const data = payload as Omit<Review, "original_request">;
    const { base, signature, decisions, traces, assessment, ...project } = data;
    if (
      base.original_request !== text ||
      !/^[a-f0-9]{64}$/.test(signature) ||
      (previous &&
        (previous.signature !== signature ||
          JSON.stringify(base) !== JSON.stringify(previous.base)))
    )
      throw invalid;
    const result = { ...project, original_request: text };
    const resolved = new Set(
      decisions.filter((q) => q.status === "resolved").flatMap((q) => q.requirement_ids),
    );
    if (!isProjectResult(result, resolved)) throw invalid;
    const baseConfirmed = new Set(base.requirements.confirmed.map((r) => r.id));
    if (
      result.requirements.confirmed.some((r) => !baseConfirmed.has(r.id) && !resolved.has(r.id)) ||
      base.requirements.confirmed.some(
        (r) =>
          !result.requirements.confirmed.some(
            (c) => c.id === r.id && c.text === r.text && c.kind === r.kind,
          ),
      ) ||
      base.requirements.missing.some((r) => r.evidence !== null) ||
      [...base.requirements.confirmed, ...base.requirements.unclear].some((r) => !r.evidence)
    )
      throw invalid;
    const original = [
      ...base.requirements.confirmed,
      ...base.requirements.unclear,
      ...base.requirements.missing,
    ];
    const current = [
      ...result.requirements.confirmed,
      ...result.requirements.unclear,
      ...result.requirements.missing,
    ];
    if (
      original.length !== current.length ||
      traces.length !== current.length ||
      original.some(
        (r) =>
          !isRequirement(r) ||
          current.find((c) => c.id === r.id)?.evidence !== r.evidence ||
          !validTrace(text, r, traces.find((t) => t.requirement_id === r.id)!),
      )
    )
      throw invalid;
    for (const item of current) {
      const before = original.find((r) => r.id === item.id)!;
      if (item.category !== before.category) throw invalid;
      if (!resolved.has(item.id)) {
        if (item.text !== before.text || item.kind !== before.kind || item.reason !== before.reason)
          throw invalid;
        continue;
      }
      const answer = decisions.find((q) => q.requirement_ids.includes(item.id))?.answer;
      const statement = answer?.trim().replace(/\.$/, "").trim();
      const label = item.category[0].toUpperCase() + item.category.slice(1);
      if (!statement || (item.text !== statement && item.text !== label + " — " + statement))
        throw invalid;
    }
    const ids = new Set(original.map((r) => r.id));
    const linked = decisions.flatMap((q) => q.requirement_ids);
    if (
      new Set(linked).size !== linked.length ||
      result.questions.length !== decisions.filter((q) => q.status !== "resolved").length
    )
      throw invalid;
    if (
      ids.size !== original.length ||
      new Set(decisions.map((q) => q.id)).size !== decisions.length ||
      !decisions.every(
        (q) =>
          isNonblank(q.id) &&
          isNonblank(q.text) &&
          isNonblank(q.explanation) &&
          q.source === "client_answer" &&
          q.answer === (answers[q.id] ?? null) &&
          ["high", "medium", "low"].includes(q.priority) &&
          isStringArray(q.conflict_ids) &&
          isStringArray(q.requirement_ids) &&
          q.requirement_ids.length > 0 &&
          q.requirement_ids.every((id) => ids.has(id) && !baseConfirmed.has(id)) &&
          q.conflict_ids.every((id) => ids.has(id)) &&
          (q.answer
            ? ["resolved", "unresolved", "conflict"].includes(q.status)
            : q.status === "unanswered") &&
          (q.status === "resolved"
            ? q.requirement_ids.every((id) =>
                result.requirements.confirmed.some((r) => r.id === id),
              )
            : result.questions.some(
                (item) =>
                  item.id === q.id &&
                  item.priority === q.priority &&
                  item.text === q.text &&
                  item.requirement_ids.join() === q.requirement_ids.join(),
              )),
      ) ||
      Object.keys(answers).some((id) => !decisions.some((q) => q.id === id))
    )
      throw invalid;
    if (
      previous &&
      (previous.decisions.length !== decisions.length ||
        previous.decisions.some(
          (q, i) =>
            q.id !== decisions[i].id ||
            q.text !== decisions[i].text ||
            q.requirement_ids.join() !== decisions[i].requirement_ids.join(),
        ))
    )
      throw invalid;
    const { score, blockers, risks } = assessment;
    const weights = { critical: 16, high: 6, moderate: 3, minor: 1 };
    // Python round() breaks exact ties toward the nearest even integer.
    const raw = 2500 / (25 + risks.reduce((sum, risk) => sum + risk.weight, 0));
    const rounded = Math.round(raw);
    const expected = original.length ? rounded - (rounded - raw === 0.5 ? rounded % 2 : 0) : null;
    if (
      score !== expected ||
      result.questions.some(
        (q) =>
          !risks.some(
            (r) =>
              r.question_id === q.id &&
              q.requirement_ids.every((id) => r.requirement_ids.includes(id)),
          ),
      ) ||
      new Set(risks.map((r) => r.question_id)).size !== risks.length ||
      (score !== null && (!Number.isInteger(score) || score < 0 || score > 100)) ||
      blockers !== risks.filter((r) => r.severity === "critical").length ||
      !risks.every(
        (r) =>
          ["critical", "high", "moderate", "minor"].includes(r.severity) &&
          ["open", "conflict"].includes(r.status) &&
          r.weight === weights[r.severity] &&
          [r.title, r.explanation, r.impact, r.action].every(isNonblank) &&
          isStringArray(r.requirement_ids) &&
          r.requirement_ids.every((id) => ids.has(id)) &&
          (r.question_id === null || result.questions.some((q) => q.id === r.question_id)),
      )
    )
      throw invalid;
    return { ...data, original_request: text };
  } catch {
    throw invalid;
  }
}

// Only on explicit submission. A sleeping Render instance may reject the
// CORS preflight before the application can answer. Never replay the POST.
async function waitForRender(base: string, signal?: AbortSignal) {
  const controller = new AbortController();
  const abort = () => controller.abort();
  if (signal?.aborted) throw new DOMException("Request aborted", "AbortError");
  signal?.addEventListener("abort", abort);
  const timer = window.setTimeout(abort, 55000);
  try {
    for (let attempt = 0; attempt < 5 && !controller.signal.aborted; attempt++) {
      try {
        const response = await fetch(base + "/ready", {
          headers: { Accept: "application/json" },
          cache: "no-store",
          signal: controller.signal,
        });
        if (response.ok && (await response.json()).status === "ready") return;
        if (response.status < 500 || response.headers.get("Retry-After")) break;
      } catch {
        // Some startup responses lack CORS headers or contain a hosting page.
      }
      if (attempt === 4 || controller.signal.aborted) break;
      await new Promise<void>((resolve) => {
        const done = () => {
          window.clearTimeout(delay);
          controller.signal.removeEventListener("abort", done);
          resolve();
        };
        const delay = window.setTimeout(done, 3000 * 2 ** attempt);
        controller.signal.addEventListener("abort", done);
      });
    }
    if (signal?.aborted) throw new DOMException("Request aborted", "AbortError");
    throw new ApiError("PROVIDER_UNAVAILABLE",
      "Could not connect to the analysis service. Your request has been preserved. Please retry shortly.", true);
  } finally {
    window.clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}

export async function analyzeReview(
  text: string,
  signal?: AbortSignal,
  onCalls?: (count: number) => void,
  connecting?: (active: boolean) => void,
) {
  const base = getApiBaseUrl();
  if (/^https:\/\/[a-z0-9-]+\.onrender\.com$/i.test(base)) {
    connecting?.(true);
    try {
      await waitForRender(base, signal);
    } finally {
      connecting?.(false);
    }
  }
  return validateReview(
    await post(
      "/api/v2/analyze",
      { request_text: text },
      signal,
      Math.max(DEFAULT_TIMEOUT_MS, getApiTimeoutMs()),
      onCalls,
    ),
    text,
    {},
  );
}

export async function regenerateReview(previous: Review, answers: Answers, signal: AbortSignal) {
  const { base, signature } = previous;
  const entries = Object.entries(answers).map(([question_id, answer]) => ({ question_id, answer }));
  const response = await post("/api/v2/regenerate", { base, signature, answers: entries }, signal);
  return validateReview(response, previous.original_request, answers, previous);
}
