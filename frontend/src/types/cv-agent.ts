import type { RunStage, StepStatus } from "@/types/run";

export interface AtsCheck {
  name: string;
  passed: boolean;
  detail: string;
}

export interface ProjectFeedback {
  name: string;
  reason: string;
  matched_technologies: string[];
}

export interface ExperienceFeedback {
  company: string;
  title: string;
  reason: string;
  matched_terms: string[];
}

export interface TechnologyFeedback {
  name: string;
  status: "covered" | "omitted";
  reason: string;
}

export interface CompanyFeedback {
  name: string;
  researched: boolean;
  reason: string;
}

export interface CompanyInfo {
  name: string;
  url: string | null;
  researched: boolean;
  facts: string[];
  summary_angle: string | null;
  source: string | null;
  error: string | null;
}

export interface CvFeedback {
  company?: CompanyFeedback | null;
  projects: ProjectFeedback[];
  omitted_projects: ProjectFeedback[];
  experiences: ExperienceFeedback[];
  omitted_experiences: ExperienceFeedback[];
  technologies: TechnologyFeedback[];
}

export interface ScoreComponent {
  name: string;
  weight: number;
  ratio: number;
  points: number;
  detail: string;
}

export type CvSchemaId = "it" | "general";
export type CvSectionKey =
  | "summary"
  | "experience"
  | "projects"
  | "skills"
  | "education"
  | "certifications"
  | "languages"
  | "references";

export interface CvSectionOption {
  key: CvSectionKey;
  label: string;
}

export interface CvSchemaPreset {
  id: CvSchemaId;
  name: string;
  description: string;
  default_sections: CvSectionKey[];
  include_tech_links: boolean;
  include_availability: boolean;
  labels: {
    es: Record<string, string>;
    en: Record<string, string>;
  };
  available_sections: CvSectionOption[];
}

export interface SchemasResponse {
  ok: boolean;
  schemas: CvSchemaPreset[];
  error?: string;
}

export interface CvTemplateOption {
  id: string;
  name: string;
  package: string;
  file: string;
  description: string;
  style: string;
  default: boolean;
  preview_url?: string;
}

export interface TemplatesResponse {
  ok: boolean;
  templates: CvTemplateOption[];
  error?: string;
}

export interface CvResultSchema {
  id: CvSchemaId;
  name: string;
  sections: CvSectionKey[];
  include_tech_links: boolean;
  include_availability: boolean;
}

export interface RequirementCheck {
  requirement: string;
  status: "met" | "partial" | "missing";
  evidence: string | null;
}

export interface JudgeRubric {
  must_have_score: number;
  experience_score: number;
  skills_keywords_score: number;
  clarity_fit_score: number;
}

export interface AtsJudgment {
  evaluated: boolean;
  score: number | null;
  verdict: "alto" | "medio" | "bajo" | null;
  rubric: JudgeRubric | null;
  must_have: RequirementCheck[];
  nice_to_have: RequirementCheck[];
  matched_keywords: string[];
  missing_keywords: string[];
  summary: string | null;
  recommendations: string[];
  provider: string | null;
  model: string | null;
  error: string | null;
}

export type JobRequirementPriority = "must_have" | "nice_to_have";

export interface JobRequirement {
  id: string;
  text: string;
  category: string;
  priority: JobRequirementPriority;
  canonical_terms: string[];
}

export interface JobAnalysis {
  role_title: string;
  work_area: string;
  seniority: string;
  detected_lang: CvLanguage;
  recommended_schema: CvSchemaId;
  responsibilities: string[];
  requirements: JobRequirement[];
  technical_knowledge: string[];
  soft_skills: string[];
  tools_and_technologies: string[];
  experience_required: string | null;
  education_required: string | null;
  ats_keywords: string[];
}

export type MatchStatus =
  | "direct"
  | "equivalent"
  | "partial"
  | "related_non_equivalent"
  | "missing";

export type FitVerdict = "alto" | "medio" | "bajo";

export interface RequirementMatch {
  requirement_id: string;
  requirement_text: string;
  priority: JobRequirementPriority;
  status: MatchStatus;
  matched_source_ids: string[];
  matched_terms: string[];
  rationale: string;
  resolved_by: "deterministic" | "llm";
  allows_skill_claim: boolean;
}

export interface SelectionPlan {
  experience_ids: string[];
  responsibility_ids: string[];
  achievement_ids: string[];
  project_ids: string[];
  certification_ids: string[];
  skill_ids: string[];
}

export interface ScoreBreakdown {
  must_have_ratio: number;
  nice_to_have_ratio: number;
  keyword_coverage_ratio: number;
  direct_count: number;
  equivalent_count: number;
  partial_count: number;
  related_non_equivalent_count: number;
  missing_count: number;
}

export type KeywordCategory = "exact" | "equivalent" | "semantic" | "missing";

export interface KeywordMatchDetail {
  keyword: string;
  category: KeywordCategory;
  evidence_ids: string[];
  matched_terms: string[];
  rationale: string;
}

export interface KeywordAnalysis {
  exact: string[];
  equivalent: string[];
  semantic: string[];
  missing: string[];
  details: KeywordMatchDetail[];
}

export interface MatchReport {
  profile_fit_score: number;
  fit_verdict: FitVerdict;
  requirement_matches: RequirementMatch[];
  breakdown: ScoreBreakdown;
  selection_plan: SelectionPlan;
  missing_must_haves: string[];
  context_only_terms: string[];
  keyword_analysis: KeywordAnalysis;
}

export interface SchemaSuggestion {
  schema_id: CvSchemaId;
  schema_name: string;
  sections: CvSectionKey[];
  include_tech_links: boolean;
  include_availability: boolean;
  reason: string;
}

export interface PreAnalysisResult {
  mode: "analyze_only";
  candidate_name: string;
  lang: CvLanguage;
  job_analysis: JobAnalysis;
  match_report: MatchReport;
  schema_suggestion: SchemaSuggestion;
}

export interface AnalyzePayload {
  jobText: string;
  provider?: string;
  model?: string;
  analysisProvider?: string;
  analysisModel?: string;
  profile?: string;
}

export interface AnalyzeResponse {
  ok: boolean;
  canceled?: boolean;
  code?: number;
  analysis?: PreAnalysisResult | null;
  error?: string;
}

export interface TraceabilitySource {
  id: string;
  kind: string;
  text: string;
  parent_id: string | null;
}

export type TraceabilitySection =
  | "summary"
  | "experience_bullet"
  | "project_bullet"
  | "skill_group";

export interface TraceabilityEntry {
  section: TraceabilitySection;
  item_label: string;
  generated_text: string;
  source_ids: string[];
  parent_source_id: string | null;
  keywords_used: string[];
  sources: TraceabilitySource[];
}

export interface TraceabilityReport {
  entries: TraceabilityEntry[];
  cited_source_ids: string[];
  missing_source_ids: string[];
  untraced_items: string[];
}

export type AuditSeverity = "critical" | "error" | "warning" | "info";

export interface AuditIssue {
  id?: string;
  severity: AuditSeverity;
  category?: string;
  location?: string | null;
  section?: string | null;
  explanation?: string;
  suggested_fix?: string | null;
  message?: string;
  suggestion?: string | null;
  source_ids?: string[];
}

export interface AuditReport {
  evaluated?: boolean;
  document_ats_score?: number | null;
  passed: boolean;
  score?: number | null;
  summary?: string | null;
  issues: AuditIssue[];
  recommendations?: string[];
  provider?: string | null;
  model?: string | null;
  cached?: boolean;
  error?: string | null;
  caps_applied?: string[];
}

export interface TailoredBulletData {
  text: string;
  source_ids: string[];
  keywords_used: string[];
}

export type CvBullet = string | TailoredBulletData;

export interface TailoredExperienceData {
  company: string;
  title: string;
  start: string;
  end?: string | null;
  location?: string | null;
  source_experience_id?: string | null;
  bullets: CvBullet[];
}

export interface TailoredProjectData {
  name: string;
  description?: string | null;
  technologies: string[];
  link?: string | null;
  source_project_id?: string | null;
  bullets: CvBullet[];
}

export interface TailoredSkillGroupData {
  category: string;
  items: string[];
  source_skill_ids: string[];
}

export interface TailoredEducationData {
  institution: string;
  degree: string;
  dates?: string | null;
  location?: string | null;
  details?: string | null;
}

export interface TailoredCertificationData {
  name: string;
  issuer?: string | null;
  date?: string | null;
  link?: string | null;
}

export interface TailoredLanguageData {
  name: string;
  level: string;
}

export interface TailoredReferenceData {
  name: string;
  role?: string | null;
  company?: string | null;
  contact?: string | null;
}

export interface TailoredCvData {
  lang: CvLanguage;
  summary: string;
  summary_source_ids: string[];
  experience: TailoredExperienceData[];
  projects: TailoredProjectData[];
  skills: TailoredSkillGroupData[];
  education: TailoredEducationData[];
  certifications: TailoredCertificationData[];
  languages: TailoredLanguageData[];
  references: TailoredReferenceData[];
  ats_keywords_matched: string[];
  gaps: string[];
}

export interface ManualEditInfo {
  edited: boolean;
  warnings: string[];
  adjustments: string[];
  trimmed: boolean;
  page_count: number;
  llm_called: boolean;
}

export interface CvResult {
  pdf_path: string;
  json_path: string | null;
  candidate_name: string;
  lang: "es" | "en";
  schema?: CvResultSchema | null;
  template?: string | null;
  company?: CompanyInfo | null;
  job_analysis?: JobAnalysis | null;
  match_report?: MatchReport | null;
  traceability?: TraceabilityReport | null;
  audit?: AuditReport | null;
  auto_repaired?: boolean;
  auto_repair_attempts?: number;
  resolved_issues?: AuditIssue[];
  keywords: string[];
  missing_keywords: string[];
  gaps: string[];
  feedback?: CvFeedback;
  ats_passed: boolean;
  ats_score: number;
  technical_score?: number;
  judge?: AtsJudgment | null;
  score_components?: ScoreComponent[];
  checks: AtsCheck[];
  cv?: TailoredCvData | null;
  manual_edit?: ManualEditInfo | null;
}

export interface ProfileSummary {
  id: string;
  name: string;
  file: string;
  default: boolean;
  default_schema?: CvSchemaId;
}

export interface ProfilesResponse {
  ok: boolean;
  profiles: ProfileSummary[];
  error?: string;
}

export interface ImportProfileResponse {
  ok: boolean;
  canceled?: boolean;
  profile?: ProfileSummary;
  error?: string;
}

export interface ProfilePersonal {
  name: string;
  email: string;
  phone?: string | null;
  location?: string | null;
  linkedin?: string | null;
  github?: string | null;
  portfolio?: string | null;
  availability?: string | null;
  availability_en?: string | null;
}

export interface ProfileResponsibility {
  id?: string | null;
  text: string;
  tags: string[];
}

export interface ProfileAchievement {
  id?: string | null;
  text: string;
  tags: string[];
  metrics?: string[] | null;
}

export interface ProfileExperience {
  id?: string | null;
  company: string;
  company_en?: string | null;
  title: string;
  title_en?: string | null;
  start: string;
  end?: string | null;
  location?: string | null;
  achievements: ProfileAchievement[];
  responsibilities: ProfileResponsibility[];
}

export interface ProfileProject {
  id?: string | null;
  name: string;
  name_en?: string | null;
  description: string;
  technologies: string[];
  link?: string | null;
  highlights: string[];
}

export type SkillProficiency = "proven" | "basic" | "unspecified";

export interface ProfileSkillEntry {
  id?: string | null;
  name: string;
  category: string;
  concept?: string | null;
  synonyms: string[];
  proficiency: SkillProficiency;
  evidence_ids: string[];
}

export interface ProfileSkills {
  languages?: string[];
  frameworks?: string[];
  cloud?: string[];
  databases?: string[];
  tools?: string[];
  [category: string]: string[] | undefined;
}

export interface ProfileEducation {
  id?: string | null;
  institution: string;
  institution_en?: string | null;
  degree: string;
  degree_en?: string | null;
  dates?: string | null;
  location?: string | null;
  details?: string | null;
}

export interface ProfileCertification {
  id?: string | null;
  name: string;
  name_en?: string | null;
  issuer?: string | null;
  issuer_en?: string | null;
  date?: string | null;
  link?: string | null;
}

export interface ProfileLanguage {
  id?: string | null;
  name: string;
  name_en?: string | null;
  level: string;
  level_en?: string | null;
}

export interface ProfileReference {
  id?: string | null;
  name: string;
  role?: string | null;
  role_en?: string | null;
  company?: string | null;
  company_en?: string | null;
  contact?: string | null;
}

export interface ProfileData {
  schema_version?: 1 | 2;
  default_schema?: CvSchemaId | null;
  personal: ProfilePersonal;
  summary_base: string;
  experience: ProfileExperience[];
  projects: ProfileProject[];
  skills?: ProfileSkills;
  skill_entries: ProfileSkillEntry[];
  education: ProfileEducation[];
  certifications: ProfileCertification[];
  languages: ProfileLanguage[];
  references: ProfileReference[];
}

export interface ProfileDetailResponse {
  ok: boolean;
  entry?: ProfileSummary | null;
  profile?: ProfileData | null;
  error?: string;
}

export interface ProfileValidationError {
  field: string;
  message: string;
}

export interface ValidateProfileResponse {
  ok: boolean;
  errors: ProfileValidationError[];
  profile?: ProfileData | null;
}

export interface SaveProfilePayload {
  profile: ProfileData;
  id?: string;
  filename?: string;
}

export interface SaveProfileResponse {
  ok: boolean;
  entry?: ProfileSummary | null;
  profile?: ProfileData | null;
  error?: string;
}

export interface ImportDraftPayload {
  text?: string;
  pdfBase64?: string;
  provider?: string;
  model?: string;
}

export interface ImportDraftResponse {
  ok: boolean;
  profile?: ProfileData | null;
  warnings: string[];
  extracted_chars: number;
  error?: string;
}

export type DoctorCheckStatus = "ok" | "warning" | "error";

export interface DoctorCheck {
  id: string;
  label: string;
  status: DoctorCheckStatus;
  detail: string;
}

export interface DoctorReport {
  ok: boolean;
  checks: DoctorCheck[];
  summary: string;
  error?: string;
}

export interface LocalOllamaStatus {
  available: boolean;
  base_url: string;
  models: string[];
  error?: string | null;
}

export type StageRoutingPreset =
  | "all_external"
  | "hybrid_local_analysis"
  | "all_local"
  | "custom";

export interface StageRoutingConfig {
  preset: StageRoutingPreset;
  analysisProvider: string | null;
  analysisModel: string | null;
  judgeProvider: string | null;
  judgeModel: string | null;
}

export interface ConfigResponse {
  ok: boolean;
  provider?: string;
  model?: string;
  available?: string[];
  models?: Record<string, string[]>;
  local?: {
    ollama?: LocalOllamaStatus;
  };
  error?: string;
}

export type CvLanguage = "es" | "en";
export type CvLanguageOption = "auto" | CvLanguage;

export interface GenerateResponse {
  ok: boolean;
  canceled?: boolean;
  code?: number;
  pdfBase64?: string;
  fileName?: string;
  result?: CvResult | null;
  error?: string;
}

export interface ProgressEvent {
  stage: RunStage;
  message?: string;
  cached?: boolean;
  duration_ms?: number;
  status?: StepStatus;
}

export type ExpectedFit = "alto" | "medio" | "bajo";

export interface SampleJob {
  id: string;
  file: string;
  title: string;
  schema: CvSchemaId;
  expected_fit: ExpectedFit;
  description: string;
}

export interface SamplesResponse {
  ok: boolean;
  samples: SampleJob[];
  error?: string;
}

export interface SavePdfOptions {
  fileName: string;
  overwrite?: boolean;
}

export interface SavePdfResponse {
  ok: boolean;
  canceled?: boolean;
  exists?: boolean;
  fileName?: string;
  path?: string;
  error?: string;
}

export interface RerenderPayload {
  cv: TailoredCvData;
  jobText: string;
  profile?: string;
  schema?: CvSchemaId;
  sections?: CvSectionKey[];
  includeTechLinks?: boolean;
  template?: string;
  company?: CompanyInfo | null;
  baseResult?: Pick<
    CvResult,
    "job_analysis" | "match_report" | "cv" | "audit" | "judge"
  >;
}

export type JobModality = "remote" | "hybrid" | "onsite" | "unknown";
export type JobRegionFilter = "argentina" | "latam" | "remote_global" | "all";
export type JobModalityFilter = "all" | "remote" | "hybrid" | "onsite";
export type JobSourceAuthType = "public" | "optional_api_key" | "api_key";

export interface JobSourceDescriptor {
  id: string;
  name: string;
  description: string;
  auth_type: JobSourceAuthType;
  configured: boolean;
  required_env_vars: string[];
  optional_env_vars: string[];
  supports_company_boards: boolean;
  default_enabled: boolean;
  description_quality: "full" | "snippet";
  rate_limit_note: string;
  default_ttl_seconds: number;
  attribution_label: string;
  attribution_url: string;
}

export interface CuratedAtsBoard {
  platform: "greenhouse" | "lever";
  slug: string;
  name: string;
  company_url: string | null;
  region_hint: string;
}

export interface JobSourcesResponse {
  ok: boolean;
  sources: JobSourceDescriptor[];
  curated_boards: CuratedAtsBoard[];
  error?: string;
}

export interface JobSearchPayload {
  keywords?: string;
  region?: JobRegionFilter;
  modality?: JobModalityFilter;
  sources?: string[];
  atsBoards?: string[];
  limit?: number;
  forceRefresh?: boolean;
}

export interface ExternalJobListing {
  id: string;
  source: string;
  source_name: string;
  title: string;
  company: string;
  company_url: string | null;
  location: string;
  country: string | null;
  modality: JobModality;
  regions: string[];
  tags: string[];
  published_at: string | null;
  description_text: string;
  description_is_snippet: boolean;
  url: string;
  salary: string | null;
  attribution_label: string;
  attribution_url: string;
}

export interface SourceFetchStatus {
  source: string;
  source_name: string;
  ok: boolean;
  cached: boolean;
  count: number;
  error: string | null;
  warning: string | null;
  fetched_at: string | null;
  ttl_seconds: number;
}

export interface JobSearchResponse {
  ok: boolean;
  jobs: ExternalJobListing[];
  total: number;
  statuses: SourceFetchStatus[];
  error?: string;
}

export interface ExtensionConfigResponse {
  ok: boolean;
  token?: string;
  server_url?: string;
  active_profile?: string | null;
  error?: string;
}

export interface ExtensionHandoffData {
  id: string;
  created_at: string;
  job_text: string;
  title: string;
  company: string;
  company_url: string | null;
  location: string;
  source_url: string | null;
  source_portal: string | null;
  profile: string | null;
  analysis: PreAnalysisResult | null;
}

export interface ExtensionHandoffResponse {
  ok: boolean;
  handoff: ExtensionHandoffData | null;
  error?: string;
}

export interface CvAgentApi {
  getConfig: () => Promise<ConfigResponse>;
  getExtensionConfig: () => Promise<ExtensionConfigResponse>;
  setActiveProfile: (
    profileId: string,
  ) => Promise<{ ok: boolean; active_profile?: string; error?: string }>;
  getExtensionHandoff: (handoffId?: string) => Promise<ExtensionHandoffResponse>;
  listProfiles: () => Promise<ProfilesResponse>;
  getProfile: (id: string) => Promise<ProfileDetailResponse>;
  validateProfile: (profile: ProfileData) => Promise<ValidateProfileResponse>;
  saveProfile: (payload: SaveProfilePayload) => Promise<SaveProfileResponse>;
  importProfileDraft: (
    payload: ImportDraftPayload,
  ) => Promise<ImportDraftResponse>;
  runDoctor: () => Promise<DoctorReport>;
  listSchemas?: () => Promise<SchemasResponse>;
  listTemplates?: () => Promise<TemplatesResponse>;
  listJobSources?: () => Promise<JobSourcesResponse>;
  searchJobs?: (payload: JobSearchPayload) => Promise<JobSearchResponse>;
  importProfile: () => Promise<ImportProfileResponse>;
  analyze: (payload: AnalyzePayload) => Promise<AnalyzeResponse>;
  generate: (payload: {
    jobText: string;
    provider?: string;
    model?: string;
    analysisProvider?: string;
    analysisModel?: string;
    judgeProvider?: string;
    judgeModel?: string;
    profile?: string;
    company?: string;
    companyUrl?: string;
    lang?: CvLanguage;
    schema?: CvSchemaId;
    sections?: CvSectionKey[];
    includeTechLinks?: boolean;
    template?: string;
    useJudge?: boolean;
    autoRepair?: boolean;
  }) => Promise<GenerateResponse>;
  rerender?: (payload: RerenderPayload) => Promise<GenerateResponse>;
  cancel: () => Promise<{ ok: boolean }>;
  listSamples?: () => Promise<SamplesResponse>;
  loadSample: (sampleId?: string) => Promise<string>;
  savePdf: (options: SavePdfOptions) => Promise<SavePdfResponse>;
  discardPdf?: () => Promise<{ ok: boolean }>;
  openPdf: () => Promise<{ ok: boolean; error?: string }>;
  revealPdf: () => Promise<{ ok: boolean; error?: string }>;
  onProgress: (callback: (event: ProgressEvent) => void) => () => void;
}
