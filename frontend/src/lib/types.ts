export interface UserPreferences {
  preferred_qualification: string;
  preferred_institution: string;
  expected_graduation_year: number;
  target_experience_level: string;
  salary_min_lpa: number;
  salary_max_lpa: number;
  salary_currency: string;
  primary_location: string;
  preferred_locations: string[];
  employment_types: string[];
  preferred_roles: string[];
  open_to_remote: boolean;
  weight_technical: number;
  weight_role: number;
  weight_education: number;
  weight_experience: number;
  weight_location: number;
  weight_salary: number;
  search_schedule: "manual" | "every_6h" | "every_12h" | "daily";
  auto_discover_on_upload: boolean;
  auto_submit_when_confident: boolean;
  browser_engine?: "playwright" | "selenium";
  ai_provider: "local" | "ollama" | "openai";
  allow_external_ai: boolean;
  dark_mode: boolean;
}

export interface User {
  id: string;
  username: string;
  email: string;
  full_name: string;
  phone: string;
  location: string;
  email_verified?: boolean;
  mfa_enabled?: boolean;
  is_staff?: boolean;
  last_password_change_at?: string | null;
  date_joined: string;
  preferences: UserPreferences;
}

export interface SessionRecord {
  id: string;
  ip_address: string | null;
  user_agent: string;
  remember_me: boolean;
  created_at: string;
  last_seen_at: string;
  expires_at: string | null;
  is_current: boolean;
}

export interface FieldProvenance {
  value: unknown;
  source: string;
  confidence: number;
  verification_status: "unverified" | "verified" | "corrected" | "rejected";
  last_updated: string;
}

export interface EducationItem {
  id: string;
  institution: string;
  degree: string;
  field_of_study: string;
  start_year: number | null;
  end_year: number | null;
  grade: string;
  source: string;
  confidence: number;
  verification_status: string;
}

export interface SkillItem {
  id: string;
  name: string;
  canonical_name: string;
  category: string;
  proficiency: string;
  source: string;
  confidence: number;
  verification_status: string;
}

export interface ProjectItem {
  id: string;
  title: string;
  description: string;
  technologies: string[];
  role: string;
  url: string;
  verification_status: string;
}

export interface ExperienceItem {
  id: string;
  company: string;
  title: string;
  experience_type: string;
  location: string;
  start_date: string;
  end_date: string;
  duration_months: number;
  description: string;
  technologies: string[];
  verification_status: string;
}

export interface CertificationItem {
  id: string;
  name: string;
  issuer: string;
  issue_date: string;
  verification_status: string;
}

export interface CandidateProfile {
  id: string;
  full_name: string;
  email: string;
  phone: string;
  location: string;
  summary: string;
  college_university: string;
  degree: string;
  branch: string;
  graduation_year: number | null;
  cgpa_or_percentage: string;
  total_experience_years: number;
  portfolio_links: Record<string, unknown>;
  achievements: string[];
  publications: string[];
  field_metadata: Record<string, FieldProvenance>;
  educations: EducationItem[];
  skills: SkillItem[];
  projects: ProjectItem[];
  experiences: ExperienceItem[];
  certifications: CertificationItem[];
  updated_at: string;
}

export interface ResumeVersion {
  id: string;
  version_name: string;
  role_tag: string;
  highlighted_skills: string[];
  highlighted_projects: string[];
  is_tailored: boolean;
  factual_integrity_verified: boolean;
  download_url: string | null;
  created_at: string;
}

export interface Resume {
  id: string;
  title: string;
  role_tag: string;
  original_filename: string;
  file_format: string;
  file_size_bytes: number;
  is_default: boolean;
  download_url: string;
  parse_warnings: string[];
  versions: ResumeVersion[];
  created_at: string;
}

export interface JobMatchSummary {
  overall_score: number;
  classification: "excellent" | "strong" | "potential" | "weak";
  eligibility_status: "eligible" | "conditional" | "ineligible";
  eligibility_warnings: string[];
  technical_score: number;
  role_score: number;
  education_score: number;
  experience_score: number;
  location_score: number;
  salary_score: number;
  confirmed_matching_skills: string[];
  partially_demonstrated_skills: string[];
  missing_skills: string[];
  mandatory_unmet: string[];
  experience_gap_text: string;
  explanation: string;
  recommended_resume_id: string | null;
}

export interface Job {
  id: string;
  title: string;
  company: string;
  company_name: string;
  company_industry: string;
  location: string;
  city: string;
  country: string;
  work_mode: string;
  employment_type: string;
  experience_level: string;
  min_experience_years: number;
  max_experience_years: number | null;
  salary_text: string;
  salary_min_lpa: number | null;
  salary_max_lpa: number | null;
  published_at: string | null;
  discovered_at: string;
  source_code: string;
  ats_platform: string;
  apply_url: string;
  skills_required: string[];
  is_active: boolean;
  short_description: string;
  description?: string;
  match: JobMatchSummary | null;
  saved_state: "saved" | "shortlisted" | "ignored" | null;
  application_status: string | null;
  application_id: string | null;
}

export interface MissingQuestion {
  field_key: string;
  question: string;
  field_type: string;
  required: boolean;
  options: string[];
  category: string;
  is_sensitive: boolean;
  suggested_answer?: string;
}

export interface ApplicationLog {
  id: string;
  step: string;
  level: string;
  message: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface ApplicationAnswer {
  id: string;
  field_key: string;
  question_text: string;
  answer_text: string;
  field_type: string;
  source: string;
}

export interface ApplicationRecord {
  id: string;
  job: string;
  job_title: string;
  company_name: string;
  job_location: string;
  job_apply_url: string;
  job_source: string;
  job_ats: string;
  resume_title: string;
  status: string;
  adapter_used: string;
  match_score: number;
  started_at: string | null;
  completed_at: string | null;
  submitted_at: string | null;
  confirmation_reference: string;
  submission_evidence: Record<string, unknown>;
  error_message: string;
  pause_reason: string;
  missing_questions: MissingQuestion[];
  handoff_payload: {
    apply_url?: string;
    adapter?: string;
    reason?: string;
    resume_filename?: string;
    prepared_answers?: Array<{ question: string; answer: unknown }>;
  };
  interview_date: string | null;
  interview_notes: string;
  notes: string;
  answers: ApplicationAnswer[];
  logs: ApplicationLog[];
  updated_at: string;
}

export interface MemoryEntry {
  id: string;
  original_question: string;
  normalized_question: string;
  answer: string;
  category: string;
  source: string;
  verification_status: string;
  confidence: number;
  last_confirmed_at: string | null;
  reuse_permission: "always" | "ask_each_time" | "never";
  is_sensitive: boolean;
  application_history: Array<{
    application_id: string;
    company: string;
    position: string;
    used_at: string;
  }>;
  updated_at: string;
}

export interface CompanyRecord {
  id: string;
  name: string;
  slug: string;
  website: string;
  careers_url: string;
  ats_platform: string;
  ats_board_token: string;
  industry: string;
  company_type: string;
  locations: string[];
  hires_freshers: boolean;
  connector_status: string;
  last_checked_at: string | null;
  last_error: string;
  available_jobs_count: number;
  application_method: string;
}

export interface JobSourceRecord {
  id: string;
  code: string;
  name: string;
  category: string;
  automation_status: string;
  discovery_supported: boolean;
  job_details_supported: boolean;
  form_detection_supported: boolean;
  form_filling_supported: boolean;
  submission_supported: boolean;
  auth_required: boolean;
  manual_intervention_required: boolean;
  known_limitations: string;
  official_docs_url: string;
  is_enabled: boolean;
  last_run_at: string | null;
  last_error: string;
  total_jobs_discovered: number;
}

export interface NotificationRecord {
  id: string;
  notification_type: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface AutomationTaskRecord {
  id: string;
  name: string;
  task_type: string;
  schedule: string;
  is_enabled: boolean;
  is_paused: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
}

export interface AutomationRunRecord {
  id: string;
  trigger: string;
  status: string;
  new_jobs_found: number;
  matches_updated: number;
  error_message: string;
  started_at: string;
  finished_at: string | null;
}

export interface DashboardOverview {
  metrics: Record<string, number>;
  status_breakdown: Record<string, number>;
  top_sources: Array<{ source_code: string; count: number }>;
  recent_runs: AutomationRunRecord[];
  recent_applications: Array<{
    id: string;
    job__title: string;
    job__company__name: string;
    status: string;
    match_score: number;
    confirmation_reference: string;
    updated_at: string;
  }>;
}
