import type { AnalysisResult, ClarificationQuestion, ProjectResult } from "./contracts";
import type { Trace } from "../components/requirement-analysis/Source";

export interface Decision extends ClarificationQuestion {
  answer: string | null;
  source: "client_answer";
  status: "unanswered" | "unresolved" | "conflict" | "resolved";
  explanation: string;
  conflict_ids: string[];
}

export interface Risk {
  title: string;
  severity: "critical" | "high" | "moderate" | "minor";
  weight: number;
  status: "open" | "conflict";
  explanation: string;
  impact: string;
  action: string;
  requirement_ids: string[];
  question_id: string | null;
}

export interface Review extends ProjectResult {
  base: AnalysisResult;
  signature: string;
  decisions: Decision[];
  traces: Trace[];
  assessment: { score: number | null; blockers: number; risks: Risk[] };
}

export type Answers = Record<string, string>;
