export type RunStatus = "idle" | "generating" | "success" | "error";

export type RunStage =
  | "idle"
  | "loading"
  | "company"
  | "llm"
  | "rendering"
  | "ats"
  | "judge"
  | "done";
