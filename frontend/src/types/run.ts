export type RunStatus = "idle" | "generating" | "success" | "error";

export type RunStage =
  | "idle"
  | "loading"
  | "analyzing_job"
  | "matching"
  | "company"
  | "llm"
  | "rendering"
  | "ats"
  | "auditing"
  | "judge"
  | "done";

export type StepStatus =
  | "pending"
  | "active"
  | "completed"
  | "cached"
  | "error";

export interface StageTelemetry {
  status: StepStatus;
  startedAt?: number;
  endedAt?: number;
  durationMs?: number;
  cached?: boolean;
  message?: string;
}

export type StageHistory = Partial<Record<RunStage, StageTelemetry>>;
