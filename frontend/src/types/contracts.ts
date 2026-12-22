export type RequirementCategory =
  | "scope"
  | "objective"
  | "functionality"
  | "design"
  | "technical"
  | "content"
  | "responsibility"
  | "timeline"
  | "budget"
  | "constraint"
  | "acceptance"
  | "deployment"
  | "other";

export type RequirementKind =
  | "deliverable"
  | "constraint"
  | "exclusion"
  | "decision"
  | "context";

export type Priority = "high" | "medium" | "low";

export type SectionKey =
  | "objective"
  | "scope"
  | "features"
  | "design"
  | "technical"
  | "content"
  | "responsibilities"
  | "constraints"
  | "exclusions"
  | "timeline"
  | "budget"
  | "deployment"
  | "acceptance"
  | "other";

export type ErrorCode =
  | "INVALID_INPUT"
  | "PROVIDER_NOT_CONFIGURED"
  | "PROVIDER_TIMEOUT"
  | "PROVIDER_UNAVAILABLE"
  | "INVALID_MODEL_OUTPUT"
  | "INTERNAL_ERROR";

export interface AnalyzeRequest {
  request_text: string;
}

export interface Requirement {
  id: string;
  category: RequirementCategory;
  kind: RequirementKind;
  text: string;
  evidence: string | null;
  reason: string;
}

export interface RequirementGroups {
  confirmed: Requirement[];
  unclear: Requirement[];
  missing: Requirement[];
}

export interface AnalysisResult {
  original_request: string;
  requirements: RequirementGroups;
}

export interface BriefItem {
  text: string;
  requirement_ids: string[];
}

export interface BriefSection {
  key: SectionKey;
  label: string;
  items: BriefItem[];
}

export interface ProjectBrief {
  title: string;
  sections: BriefSection[];
}

export interface Deliverable {
  id: string;
  text: string;
  requirement_ids: string[];
}

export interface ClarificationQuestion {
  id: string;
  text: string;
  priority: Priority;
  requirement_ids: string[];
}

export interface BriefResult {
  brief: ProjectBrief;
  deliverables: Deliverable[];
  questions: ClarificationQuestion[];
}

export interface ProjectResult extends AnalysisResult, BriefResult {}

export interface ErrorResponse {
  error: {
    code: ErrorCode;
    message: string;
    retryable: boolean;
  };
}
