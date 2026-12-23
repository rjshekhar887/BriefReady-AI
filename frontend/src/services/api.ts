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

const DEFAULT_TIMEOUT_MS = 45_000;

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
const kinds: RequirementKind[] = [
  "deliverable",
  "constraint",
  "exclusion",
  "decision",
  "context",
];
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
    actual.length === keys.length &&
    actual.every((key, index) => key === [...keys].sort()[index])
  );
}

function isNonblank(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function isStringArray(value: unknown): value is string[] {
  return (
    Array.isArray(value) &&
    value.every(isNonblank) &&
    new Set(value).size === value.length
  );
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
  if (
    !isRecord(value) ||
    !hasExactKeys(value, ["error"]) ||
    !isRecord(value.error)
  ) {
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

function isProjectResult(value: unknown): value is ProjectResult {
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
    if (
      requirement.evidence !== null &&
      !value.original_request.includes(requirement.evidence)
    ) {
      return false;
    }
  }

  const confirmed = value.requirements.confirmed;
  const unclear = value.requirements.unclear;
  const missing = value.requirements.missing;
  for (const requirement of confirmed) {
    if (requirement.evidence === null) return false;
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
        item.requirement_ids.some(
          (id) => !confirmed.some((requirement) => requirement.id === id),
        )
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
            (requirement) =>
              requirement.id === id && requirement.kind === "deliverable",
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
    throw new ApiError(
      "INVALID_INPUT",
      "Enter a nonblank project request.",
      false,
    );
  }
  if (getUnicodeLength(requestText) > 10_000) {
    throw new ApiError(
      "INVALID_INPUT",
      "The request must be at most 10,000 characters.",
      false,
    );
  }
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
    const response = await fetch(`${baseUrl}/api/v1/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request_text: requestText }),
      signal: controller.signal,
    });

    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      throw new ApiError(
        "INVALID_MODEL_OUTPUT",
        "The server returned an invalid response.",
        true,
      );
    }

    if (!response.ok) {
      if (isErrorResponse(payload)) {
        throw new ApiError(
          payload.error.code,
          payload.error.message,
          payload.error.retryable,
        );
      }
      throw new ApiError(
        "INTERNAL_ERROR",
        "The server returned an unexpected error.",
        false,
      );
    }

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
  } catch (error) {
    if (externalSignal?.aborted) {
      throw new DOMException("Request aborted", "AbortError");
    }
    if (timedOut) {
      throw new ApiError(
        "PROVIDER_TIMEOUT",
        "The analysis took too long. Please try again.",
        true,
      );
    }
    if (error instanceof ApiError) throw error;
    throw new ApiError(
      "PROVIDER_UNAVAILABLE",
      "The analysis service could not be reached.",
      true,
    );
  } finally {
    window.clearTimeout(timeout);
    externalSignal?.removeEventListener("abort", abortFromCaller);
  }
}
