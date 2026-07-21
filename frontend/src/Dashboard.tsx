import React, { useEffect, useMemo, useState } from "react";
import { AlertTriangle, BarChart3, ChevronDown, ChevronUp, FileSearch, FileUp, GripVertical, LoaderCircle, RefreshCw, Trash2 } from "lucide-react";

export interface DashboardConfig {
  apiKey: string;
  baseUrl: string;
}

type NumberField = number | "";
type ViewName = "home" | "profile" | "preview" | "conversations" | "indexing" | "debug" | "account";
type SectionName = "experiences" | "projects" | "skills" | "education" | "certifications" | "achievements" | "personal_topics";
type Visibility = "public" | "private";
type ConversationFilter =
  | { kind: "all"; label: string }
  | { kind: "weak"; label: string }
  | { kind: "source"; sourceId: string; label: string };

interface Experience {
  id?: string;
  organization: string;
  role: string;
  start_month: NumberField;
  start_year: NumberField;
  end_month: NumberField;
  end_year: NumberField;
  is_current: boolean;
  summary: string;
  outcome: string;
  featured: boolean;
  visibility: Visibility;
  display_order: number;
  answer_priority: number;
}

interface Project {
  id?: string;
  name: string;
  summary: string;
  problem: string;
  contribution: string;
  outcome: string;
  measurable_impact: string;
  technologies: string[];
  collaborators: string[];
  links: string[];
  start_month: NumberField;
  start_year: NumberField;
  end_month: NumberField;
  end_year: NumberField;
  is_current: boolean;
  featured: boolean;
  visibility: Visibility;
  display_order: number;
  answer_priority: number;
}

interface Skill {
  id?: string;
  name: string;
  category: string;
  aliases: string[];
  context: string;
  evidence: string;
  visibility: Visibility;
  display_order: number;
  answer_priority: number;
}

interface Education {
  id?: string;
  institution: string;
  credential: string;
  field: string;
  start_month: NumberField;
  start_year: NumberField;
  end_month: NumberField;
  end_year: NumberField;
  is_current: boolean;
  summary: string;
  outcome: string;
  visibility: Visibility;
  display_order: number;
  answer_priority: number;
}

interface Achievement {
  id?: string;
  title: string;
  summary: string;
  outcome: string;
  month: NumberField;
  year: NumberField;
  featured: boolean;
  visibility: Visibility;
  display_order: number;
  answer_priority: number;
}

interface Certification {
  id?: string;
  name: string;
  issuer: string;
  issue_month: NumberField;
  issue_year: NumberField;
  expiration_month: NumberField;
  expiration_year: NumberField;
  credential_id: string;
  credential_url: string;
  summary: string;
  evidence: string;
  visibility: Visibility;
  display_order: number;
  answer_priority: number;
}

interface PersonalTopic {
  id?: string;
  category: string;
  detail: string;
  approved: boolean;
  featured: boolean;
  display_order: number;
  answer_priority: number;
}

interface ProfileDraft {
  owner_id: string;
  owner_name: string;
  experiences: Experience[];
  projects: Project[];
  skills: Skill[];
  education: Education[];
  certifications: Certification[];
  achievements: Achievement[];
  personal_topics: PersonalTopic[];
  published_version: number | null;
  candidate_version: number | null;
  has_published_snapshot: boolean;
}

type CanonicalSnapshot = Partial<ProfileDraft> & {
  version?: number;
  published_at?: string;
};

interface PublishedSnapshot {
  version: number;
  published_at: string;
  activated_at: string | null;
  publication_status: "candidate" | "active" | "superseded";
  is_active: boolean;
  snapshot: CanonicalSnapshot;
}

interface ProfileVersion {
  version: number;
  published_at: string;
  activated_at: string | null;
  publication_status: "candidate" | "active" | "superseded";
  is_active: boolean;
}

interface IndexStatus {
  owner_id: string;
  published_version: number | null;
  candidate_version: number | null;
  indexed_version: number | null;
  indexed_backend_version: string | null;
  indexed_at: string | null;
  chunk_count: number;
  is_stale: boolean;
  requested_embedding_provider: string | null;
  actual_embedding_provider: string | null;
  embedding_model: string | null;
  embedding_fallback_used: boolean;
  last_embedding_error: string | null;
}

interface IndexChunk {
  id: string;
  source_type: string;
  source_id: string;
  title: string;
}

interface IndexResponse extends IndexStatus {
  chunks: IndexChunk[];
}

interface AskEvidence {
  source_type: string;
  source_id: string;
  title: string;
  quote: string;
}

interface AskResponse {
  answer: string;
  evidence: AskEvidence[];
  snapshot_version: number;
  status: "SUPPORTED" | "PARTIAL" | "UNANSWERABLE";
  knowledge_backend: string;
  knowledge_backend_version: string;
  unsupported_questions: string[];
}

interface RetrievalDebugCandidate {
  rank: number;
  chunk_id: string;
  source_type: string;
  source_id: string;
  title: string;
  quote: string;
  vector_score: number;
  lexical_overlap: number;
  final_relevance: number;
  selected: boolean;
  metadata: Record<string, unknown>;
}

interface RetrievalDebugSubquestion {
  text: string;
  allowed: boolean;
  domain: string;
  reason: string;
}

interface RetrievalDebugResponse {
  question: string;
  answer_status: AskResponse["status"];
  snapshot_version: number;
  knowledge_backend: string;
  knowledge_backend_version: string;
  planned_subquestions: RetrievalDebugSubquestion[];
  unsupported_questions: string[];
  query_terms: string[];
  expanded_terms: string[];
  selected_evidence: AskEvidence[];
  candidates: RetrievalDebugCandidate[];
}

interface RetrievalEvalCase {
  id: string;
  category: string;
  question: string;
  expected_status: AskResponse["status"];
  actual_status: AskResponse["status"];
  expected_source_ids: string[];
  selected_source_ids: string[];
  expected_source_types: string[];
  selected_source_types: string[];
  top_candidate_title: string | null;
  top_candidate_source_type: string | null;
  top_candidate_relevance: number | null;
  selected_evidence: AskEvidence[];
  passed: boolean;
}

interface RetrievalEvalBackendCase {
  backend_name: string;
  backend_version: string;
  category: string;
  passed: boolean;
  actual_status: AskResponse["status"] | "ERROR";
  selected_source_ids: string[];
  selected_source_types: string[];
  top_candidate_title: string | null;
  top_candidate_source_type: string | null;
  top_candidate_relevance: number | null;
  latency_ms: number | null;
  error: string | null;
}

interface RetrievalEvalCategorySummary {
  category: string;
  total: number;
  passed: number;
  failed: number;
  pass_rate: number;
}

interface RetrievalEvalBackendSummary {
  backend_name: string;
  backend_version: string;
  total: number;
  passed: number;
  failed: number;
  pass_rate: number;
  errors: number;
  average_latency_ms: number | null;
  categories: Record<string, RetrievalEvalCategorySummary>;
}

interface RetrievalEvalResponse {
  total: number;
  passed: number;
  failed: number;
  pass_rate: number;
  failed_case_ids: string[];
  cases: RetrievalEvalCase[];
  backend_results: Record<string, RetrievalEvalBackendCase[]>;
  category_results: Record<string, RetrievalEvalCategorySummary>;
  backend_summaries: Record<string, RetrievalEvalBackendSummary>;
}

interface EvidenceSourceTypeMetric {
  source_type: string;
  usage_count: number;
}

interface ProfileTopicMetric {
  source_type: string;
  source_id: string;
  title: string;
  usage_count: number;
}

interface AnalyticsSummary {
  total_conversations: number;
  total_questions: number;
  answer_status_counts: Record<AskResponse["status"], number>;
  weak_answer_count: number;
  weak_conversation_count: number;
  high_friction_conversation_count: number;
  weak_answer_rate: number;
  answer_quality_score: number;
  content_gap_count: number;
  open_content_gap_count: number;
  top_evidence_source_types: EvidenceSourceTypeMetric[];
  top_profile_topics: ProfileTopicMetric[];
}

interface ContentGap {
  id: string;
  sample_question: string;
  answer_status: AskResponse["status"];
  inferred_topic: string;
  linked_source_type: string | null;
  linked_source_id: string | null;
  workflow_status: "open" | "resolved" | "ignored";
  owner_notes: string | null;
  occurrence_count: number;
  first_seen_at: string;
  last_seen_at: string;
}

interface ContentGapList {
  total: number;
  gaps: ContentGap[];
}

interface ConversationSummary {
  id: string;
  session_id: string;
  date: string;
  started_at: string;
  ended_at: string | null;
  message_count: number;
  latest_question: string | null;
  latest_answer: string | null;
  answer_status_counts: Record<AskResponse["status"], number>;
  evidence_source_ids: string[];
  evidence_titles: string[];
}

interface ConversationList {
  total: number;
  conversations: ConversationSummary[];
}

interface ConversationEvidence {
  source_type: string;
  source_id: string;
  title: string;
  quote: string;
}

interface ConversationMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  answer_status: AskResponse["status"] | null;
  profile_snapshot_version: number | null;
  knowledge_backend: string | null;
  knowledge_backend_version: string | null;
  unsupported_questions: string[];
  created_at: string;
  evidence: ConversationEvidence[];
}

interface ConversationDetail extends ConversationSummary {
  messages: ConversationMessage[];
}

interface ApiIssue {
  field: string;
  message: string;
}

interface ResumeImportResponse {
  filename: string;
  profile: Pick<ProfileDraft, "owner_name" | "experiences" | "projects" | "skills" | "education" | "certifications" | "achievements">;
  generated_fields: string[];
  warnings: string[];
}

interface ResumeImportSummary {
  filename: string;
  added: number;
  duplicates: number;
  generated: number;
  warnings: string[];
}

interface AccountDetails {
  name: string;
  email: string;
  organization: string;
  timezone: string;
}

const emptyExperience = (displayOrder: number): Experience => ({
  organization: "",
  role: "",
  start_month: "",
  start_year: "",
  end_month: "",
  end_year: "",
  is_current: false,
  summary: "",
  outcome: "",
  featured: false,
  visibility: "public",
  display_order: displayOrder,
  answer_priority: displayOrder,
});

const emptyProject = (displayOrder: number): Project => ({
  name: "",
  summary: "",
  problem: "",
  contribution: "",
  outcome: "",
  measurable_impact: "",
  technologies: [],
  collaborators: [],
  links: [],
  start_month: "",
  start_year: "",
  end_month: "",
  end_year: "",
  is_current: false,
  featured: false,
  visibility: "public",
  display_order: displayOrder,
  answer_priority: displayOrder,
});

const emptySkill = (displayOrder: number): Skill => ({
  name: "",
  category: "",
  aliases: [],
  context: "",
  evidence: "",
  visibility: "public",
  display_order: displayOrder,
  answer_priority: displayOrder,
});

const emptyEducation = (displayOrder: number): Education => ({
  institution: "",
  credential: "",
  field: "",
  start_month: "",
  start_year: "",
  end_month: "",
  end_year: "",
  is_current: false,
  summary: "",
  outcome: "",
  visibility: "public",
  display_order: displayOrder,
  answer_priority: displayOrder,
});

const emptyAchievement = (displayOrder: number): Achievement => ({
  title: "",
  summary: "",
  outcome: "",
  month: "",
  year: "",
  featured: false,
  visibility: "public",
  display_order: displayOrder,
  answer_priority: displayOrder,
});

const emptyCertification = (displayOrder: number): Certification => ({
  name: "",
  issuer: "",
  issue_month: "",
  issue_year: "",
  expiration_month: "",
  expiration_year: "",
  credential_id: "",
  credential_url: "",
  summary: "",
  evidence: "",
  visibility: "public",
  display_order: displayOrder,
  answer_priority: displayOrder,
});

const emptyPersonalTopic = (displayOrder: number): PersonalTopic => ({
  category: "",
  detail: "",
  approved: true,
  featured: false,
  display_order: displayOrder,
  answer_priority: displayOrder,
});

const sectionFactories = {
  experiences: emptyExperience,
  projects: emptyProject,
  skills: emptySkill,
  education: emptyEducation,
  certifications: emptyCertification,
  achievements: emptyAchievement,
  personal_topics: emptyPersonalTopic,
};

function toNullableNumber(value: NumberField): number | null {
  return value === "" ? null : Number(value);
}

function splitCsv(value: string): string[] {
  return value.split(",").map((item) => item.trim()).filter(Boolean);
}

function identityPart(value: unknown): string {
  return String(value ?? "").trim().toLowerCase().replace(/\s+/g, " ");
}

function identity(...values: unknown[]): string {
  return values.map(identityPart).join("|");
}

function fillMissingFields<T extends { display_order: number }>(current: T, incoming: T): T {
  const merged = { ...current } as Record<string, unknown>;
  Object.entries(incoming).forEach(([key, value]) => {
    if (key === "id" || key === "display_order") return;
    const currentValue = merged[key];
    if (Array.isArray(currentValue) && Array.isArray(value)) {
      merged[key] = [...new Set([...currentValue, ...value].filter(Boolean))];
    } else if ((currentValue === "" || currentValue === null || currentValue === undefined) && value !== "" && value !== null && value !== undefined) {
      merged[key] = value;
    }
  });
  return merged as T;
}

function mergeUniqueBy<T extends { display_order: number }>(
  existing: T[],
  incoming: T[],
  getIdentity: (item: T) => string,
): { items: T[]; added: number; duplicates: number } {
  const items = [...existing];
  const positions = new Map(items.map((item, index) => [getIdentity(item), index]));
  let added = 0;
  let duplicates = 0;
  incoming.forEach((item) => {
    const key = getIdentity(item);
    if (!key.replace(/\|/g, "")) return;
    const position = positions.get(key);
    if (position !== undefined) {
      items[position] = fillMissingFields(items[position], item);
      duplicates += 1;
      return;
    }
    positions.set(key, items.length);
    items.push(item);
    added += 1;
  });
  return {
    items: items.map((item, index) => ({ ...item, display_order: index })),
    added,
    duplicates,
  };
}

function mergeImportedProfile(current: ProfileDraft, imported: ProfileDraft) {
  const experiences = mergeUniqueBy(current.experiences, imported.experiences, (item) =>
    identity(item.organization, item.role, item.start_year, item.start_month));
  const projects = mergeUniqueBy(current.projects, imported.projects, (item) => identity(item.name));
  const skills = mergeUniqueBy(current.skills, imported.skills, (item) => identity(item.name));
  const education = mergeUniqueBy(current.education, imported.education, (item) =>
    identity(item.institution, item.credential, item.field));
  const certifications = mergeUniqueBy(current.certifications, imported.certifications, (item) =>
    identity(item.name, item.issuer));
  const achievements = mergeUniqueBy(current.achievements, imported.achievements, (item) =>
    identity(item.title, item.year, item.month));
  const results = [experiences, projects, skills, education, certifications, achievements];

  return {
    profile: {
      ...current,
      owner_name: current.owner_name.trim() || imported.owner_name,
      experiences: experiences.items,
      projects: projects.items,
      skills: skills.items,
      education: education.items,
      certifications: certifications.items,
      achievements: achievements.items,
    },
    added: results.reduce((total, result) => total + result.added, 0),
    duplicates: results.reduce((total, result) => total + result.duplicates, 0),
  };
}

function toMonthValue(month: NumberField | null | undefined, year: NumberField | null | undefined): string {
  if (!month || !year) return "";
  return `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}`;
}

function monthValuePatch(value: string): { month: NumberField; year: NumberField } {
  if (!value) return { month: "", year: "" };
  const [year, month] = value.split("-").map(Number);
  return { month, year };
}

function isDateRangeBackwards(item: {
  start_month: NumberField;
  start_year: NumberField;
  end_month: NumberField;
  end_year: NumberField;
  is_current: boolean;
}): boolean {
  if (item.is_current || !item.start_month || !item.start_year || !item.end_month || !item.end_year) return false;
  return Number(item.end_year) * 100 + Number(item.end_month) < Number(item.start_year) * 100 + Number(item.start_month);
}

function validateProfileForPublication(profile: ProfileDraft): ApiIssue[] {
  const issues: ApiIssue[] = [];
  const add = (field: string, message: string) => issues.push({ field, message });

  if (!profile.owner_name.trim()) add("owner_name", "Owner name is required.");
  if (!profile.experiences.length && !profile.projects.length) {
    add("profile", "At least one experience or project is required before publication.");
  }

  profile.experiences.forEach((item, index) => {
    const prefix = `experiences.${index}`;
    if (!item.organization.trim()) add(`${prefix}.organization`, "Organization is required.");
    if (!item.role.trim()) add(`${prefix}.role`, "Role is required.");
    validateRequiredDateRange(issues, prefix, item);
    if (!item.summary.trim()) add(`${prefix}.summary`, "Summary is required.");
  });

  profile.projects.forEach((item, index) => {
    const prefix = `projects.${index}`;
    if (!item.name.trim()) add(`${prefix}.name`, "Project name is required.");
    if (!item.summary.trim()) add(`${prefix}.summary`, "Resume description is required.");
    if (!item.problem.trim()) add(`${prefix}.problem`, "Problem is required.");
    if (!item.contribution.trim()) add(`${prefix}.contribution`, "Contribution is required.");
    validateOptionalDateRange(issues, prefix, item);
  });

  profile.skills.forEach((item, index) => {
    if (!item.name.trim()) add(`skills.${index}.name`, "Skill name is required.");
  });

  profile.education.forEach((item, index) => {
    const prefix = `education.${index}`;
    if (!item.institution.trim()) add(`${prefix}.institution`, "Institution is required.");
    if (!item.credential.trim()) add(`${prefix}.credential`, "Credential is required.");
    validateRequiredDateRange(issues, prefix, item);
  });

  profile.certifications.forEach((item, index) => {
    if (!item.name.trim()) add(`certifications.${index}.name`, "Certification name is required.");
    if (!item.issuer.trim()) add(`certifications.${index}.issuer`, "Issuer is required.");
  });

  profile.achievements.forEach((item, index) => {
    const prefix = `achievements.${index}`;
    if (!item.title.trim()) add(`${prefix}.title`, "Title is required.");
    if (!item.summary.trim()) add(`${prefix}.summary`, "Summary is required.");
  });

  profile.personal_topics.forEach((item, index) => {
    const prefix = `personal_topics.${index}`;
    if (item.approved && !item.category.trim()) add(`${prefix}.category`, "Category is required.");
    if (item.approved && !item.detail.trim()) add(`${prefix}.detail`, "Detail is required.");
  });

  return issues;
}

function validateRequiredDateRange(
  issues: ApiIssue[],
  prefix: string,
  item: { start_month: NumberField; start_year: NumberField; end_month: NumberField; end_year: NumberField; is_current: boolean },
) {
  if (!item.start_month || !item.start_year) issues.push({ field: `${prefix}.start`, message: "Start date is required." });
  if (!item.is_current && (!item.end_month || !item.end_year)) {
    issues.push({ field: `${prefix}.end`, message: "End date is required unless this is current." });
  }
  if (isDateRangeBackwards(item)) {
    issues.push({ field: `${prefix}.end`, message: "End date cannot be before start date." });
  }
}

function validateOptionalDateRange(
  issues: ApiIssue[],
  prefix: string,
  item: { start_month: NumberField; start_year: NumberField; end_month: NumberField; end_year: NumberField; is_current: boolean },
) {
  if (isDateRangeBackwards(item)) {
    issues.push({ field: `${prefix}.end`, message: "End date cannot be before start date." });
  }
}

function sectionCount(profile: Pick<ProfileDraft, SectionName>): number {
  return (
    profile.experiences.length +
    profile.projects.length +
    profile.skills.length +
    profile.education.length +
    profile.certifications.length +
    profile.achievements.length +
    profile.personal_topics.filter((topic) => topic.approved).length
  );
}

function completionScore(profile: ProfileDraft): number {
  const checks = [
    profile.owner_name.trim().length > 0,
    profile.experiences.length > 0,
    profile.experiences.every((item) => item.organization && item.role && item.summary),
    profile.projects.length > 0,
    profile.projects.every((item) => item.name && item.summary && item.problem && item.contribution),
    profile.skills.length > 0,
    profile.education.length > 0,
  ];
  return Math.round((checks.filter(Boolean).length / checks.length) * 100);
}

function missingProfileItems(profile: ProfileDraft): string[] {
  const missing: string[] = [];
  if (!profile.owner_name.trim()) missing.push("Owner name");
  if (!profile.experiences.length) missing.push("At least one experience");
  if (!profile.projects.length) missing.push("At least one project");
  if (!profile.skills.length) missing.push("Skills");
  if (!profile.education.length) missing.push("Education");
  return missing;
}

function normalizeForApi(profile: ProfileDraft) {
  return {
    owner_name: profile.owner_name,
    experiences: profile.experiences.map((exp, index) => ({
      ...exp,
      start_month: toNullableNumber(exp.start_month),
      start_year: toNullableNumber(exp.start_year),
      end_month: exp.is_current ? null : toNullableNumber(exp.end_month),
      end_year: exp.is_current ? null : toNullableNumber(exp.end_year),
      display_order: index,
    })),
    projects: profile.projects.map((project, index) => ({
      ...project,
      start_month: toNullableNumber(project.start_month),
      start_year: toNullableNumber(project.start_year),
      end_month: project.is_current ? null : toNullableNumber(project.end_month),
      end_year: project.is_current ? null : toNullableNumber(project.end_year),
      display_order: index,
    })),
    skills: profile.skills.map((skill, index) => ({ ...skill, display_order: index })),
    education: profile.education.map((item, index) => ({
      ...item,
      start_month: toNullableNumber(item.start_month),
      start_year: toNullableNumber(item.start_year),
      end_month: item.is_current ? null : toNullableNumber(item.end_month),
      end_year: item.is_current ? null : toNullableNumber(item.end_year),
      display_order: index,
    })),
    certifications: profile.certifications.map((item, index) => ({
      ...item,
      issue_month: toNullableNumber(item.issue_month),
      issue_year: toNullableNumber(item.issue_year),
      expiration_month: toNullableNumber(item.expiration_month),
      expiration_year: toNullableNumber(item.expiration_year),
      display_order: index,
    })),
    achievements: profile.achievements.map((item, index) => ({
      ...item,
      month: toNullableNumber(item.month),
      year: toNullableNumber(item.year),
      display_order: index,
    })),
    personal_topics: profile.personal_topics.map((topic, index) => ({ ...topic, display_order: index })),
  };
}

function issueMap(issues: ApiIssue[]): Record<string, string> {
  return Object.fromEntries(issues.map((issue) => [issue.field, issue.message]));
}

function hydrateDraft(draft: ProfileDraft): ProfileDraft {
  return {
    ...draft,
    experiences: (draft.experiences ?? []).map((item, index) => ({
      ...emptyExperience(index),
      ...item,
      start_month: item.start_month ?? "",
      start_year: item.start_year ?? "",
      end_month: item.end_month ?? "",
      end_year: item.end_year ?? "",
      display_order: index,
    })),
    projects: (draft.projects ?? []).map((item, index) => ({
      ...emptyProject(index),
      ...item,
      start_month: item.start_month ?? "",
      start_year: item.start_year ?? "",
      end_month: item.end_month ?? "",
      end_year: item.end_year ?? "",
      display_order: index,
    })),
    skills: (draft.skills ?? []).map((item, index) => ({ ...emptySkill(index), ...item, display_order: index })),
    education: (draft.education ?? []).map((item, index) => ({
      ...emptyEducation(index),
      ...item,
      start_month: item.start_month ?? "",
      start_year: item.start_year ?? "",
      end_month: item.end_month ?? "",
      end_year: item.end_year ?? "",
      display_order: index,
    })),
    certifications: (draft.certifications ?? []).map((item, index) => ({
      ...emptyCertification(index),
      ...item,
      issue_month: item.issue_month ?? "",
      issue_year: item.issue_year ?? "",
      expiration_month: item.expiration_month ?? "",
      expiration_year: item.expiration_year ?? "",
      display_order: index,
    })),
    achievements: (draft.achievements ?? []).map((item, index) => ({
      ...emptyAchievement(index),
      ...item,
      month: item.month ?? "",
      year: item.year ?? "",
      display_order: index,
    })),
    personal_topics: (draft.personal_topics ?? []).map((item, index) => ({
      ...emptyPersonalTopic(index),
      ...item,
      display_order: index,
    })),
  };
}

function initialView(): ViewName {
  const hash = window.location.hash.replace("#", "");
  if (hash === "profile" || hash === "preview" || hash === "conversations" || hash === "indexing" || hash === "debug" || hash === "account") return hash;
  return "home";
}

function formatPercent(value: number): string {
  return `${Math.round(value * 100)}%`;
}

function sourceTypeLabel(value: string): string {
  return value.replace(/_/g, " ");
}

function categoryLabel(value: string): string {
  return value.replace(/_/g, " ");
}

function sectionTitle(section: SectionName): string {
  return {
    experiences: "Experience",
    projects: "Projects",
    skills: "Skills",
    education: "Education",
    certifications: "Certifications",
    achievements: "Achievements",
    personal_topics: "Personal topics",
  }[section];
}

function scoreLabel(value: number): string {
  return value.toFixed(3);
}

export function Dashboard({ config }: { config: DashboardConfig }) {
  const [activeView, setActiveView] = useState<ViewName>(initialView);
  const [profile, setProfile] = useState<ProfileDraft>({
    owner_id: "",
    owner_name: "",
    experiences: [],
    projects: [],
    skills: [],
    education: [],
    certifications: [],
    achievements: [],
    personal_topics: [],
    published_version: null,
    candidate_version: null,
    has_published_snapshot: false,
  });
  const [account, setAccount] = useState<AccountDetails>({
    name: "Amrut Savadatti",
    email: "amrut@example.com",
    organization: "TAARS",
    timezone: "America/New_York",
  });
  const [published, setPublished] = useState<PublishedSnapshot | null>(null);
  const [versions, setVersions] = useState<ProfileVersion[]>([]);
  const [indexStatus, setIndexStatus] = useState<IndexStatus | null>(null);
  const [indexing, setIndexing] = useState(false);
  const [activatingVersion, setActivatingVersion] = useState<number | null>(null);
  const [question, setQuestion] = useState("What backend experience does this profile show?");
  const [asking, setAsking] = useState(false);
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [debugQuestion, setDebugQuestion] = useState("What backend experience does this profile show?");
  const [debugLimit, setDebugLimit] = useState(5);
  const [debuggingRetrieval, setDebuggingRetrieval] = useState(false);
  const [retrievalDebug, setRetrievalDebug] = useState<RetrievalDebugResponse | null>(null);
  const [runningRetrievalEval, setRunningRetrievalEval] = useState(false);
  const [retrievalEval, setRetrievalEval] = useState<RetrievalEvalResponse | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsSummary | null>(null);
  const [contentGaps, setContentGaps] = useState<ContentGap[]>([]);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [analyticsError, setAnalyticsError] = useState("");
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [selectedConversationId, setSelectedConversationId] = useState<string | null>(null);
  const [conversationDetail, setConversationDetail] = useState<ConversationDetail | null>(null);
  const [conversationFilter, setConversationFilter] = useState<ConversationFilter>({ kind: "all", label: "All conversations" });
  const [profileFocusHint, setProfileFocusHint] = useState<{ section: SectionName; question: string } | null>(null);
  const [conversationsLoading, setConversationsLoading] = useState(false);
  const [conversationsError, setConversationsError] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [importingResume, setImportingResume] = useState(false);
  const [resumeImport, setResumeImport] = useState<ResumeImportSummary | null>(null);
  const [status, setStatus] = useState("");
  const [issues, setIssues] = useState<ApiIssue[]>([]);

  const errors = useMemo(() => issueMap(issues), [issues]);
  const completion = useMemo(() => completionScore(profile), [profile]);
  const missingItems = useMemo(() => missingProfileItems(profile), [profile]);

  function navigate(view: ViewName) {
    window.location.hash = view === "home" ? "" : view;
    setActiveView(view);
  }

  async function api(path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers);
    headers.set("X-API-Key", config.apiKey);
    if (!(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
    const res = await fetch(`${config.baseUrl}${path}`, {
      ...init,
      headers,
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw { status: res.status, body };
    }
    return res.json();
  }

  async function loadProfile() {
    setLoading(true);
    setStatus("");
    try {
      setProfile(hydrateDraft((await api("/api/v1/profile")) as ProfileDraft));
      await refreshPublicationState();
    } finally {
      setLoading(false);
    }
  }

  async function optionalApi<T>(path: string): Promise<T | null> {
    try {
      return (await api(path)) as T;
    } catch {
      return null;
    }
  }

  async function refreshPublicationState() {
    const [active, currentIndex, history] = await Promise.all([
      optionalApi<PublishedSnapshot>("/api/v1/profile/published-snapshot"),
      optionalApi<IndexStatus>("/api/v1/profile/index-status"),
      optionalApi<ProfileVersion[]>("/api/v1/profile/versions"),
    ]);
    setPublished(active);
    setIndexStatus(currentIndex);
    setVersions(history ?? []);
  }

  async function refreshAnalytics() {
    setAnalyticsLoading(true);
    setAnalyticsError("");
    try {
      const [summary, gaps] = await Promise.all([
        optionalApi<AnalyticsSummary>("/api/v1/analytics/summary"),
        optionalApi<ContentGapList>("/api/v1/content-gaps"),
      ]);
      setAnalytics(summary);
      setContentGaps(gaps?.gaps ?? []);
    } catch {
      setAnalyticsError("Analytics could not be loaded.");
    } finally {
      setAnalyticsLoading(false);
    }
  }

  async function selectConversation(conversationId: string) {
    setSelectedConversationId(conversationId);
    setConversationsError("");
    try {
      setConversationDetail((await api(`/api/v1/conversations/${conversationId}`)) as ConversationDetail);
    } catch {
      setConversationDetail(null);
      setConversationsError("Conversation could not be loaded.");
    }
  }

  async function refreshConversations() {
    setConversationsLoading(true);
    setConversationsError("");
    try {
      const response = (await api("/api/v1/conversations")) as ConversationList;
      setConversations(response.conversations);
      const nextSelected = selectedConversationId && response.conversations.some((item) => item.id === selectedConversationId)
        ? selectedConversationId
        : response.conversations[0]?.id ?? null;
      if (nextSelected) {
        await selectConversation(nextSelected);
      } else {
        setSelectedConversationId(null);
        setConversationDetail(null);
      }
    } catch {
      setConversationsError("Conversations could not be loaded.");
    } finally {
      setConversationsLoading(false);
    }
  }

  function openConversationDrilldown(filter: ConversationFilter) {
    setConversationFilter(filter);
    navigate("conversations");
    if (!conversations.length) void refreshConversations();
  }

  function focusProfileFromGap(gap: ContentGap) {
    const section = likelySectionFromGap(gap);
    setProfileFocusHint({ section, question: gap.sample_question });
    navigate("profile");
  }

  async function updateContentGap(gapId: string, patch: Partial<Pick<ContentGap, "workflow_status" | "owner_notes">>) {
    const updated = (await api(`/api/v1/content-gaps/${gapId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    })) as ContentGap;
    setContentGaps((current) => current.map((gap) => gap.id === updated.id ? updated : gap));
    await refreshAnalytics();
  }

  async function indexPublishedProfile() {
    setIndexing(true);
    setStatus("");
    setAnswer(null);
    try {
      const indexed = (await api("/api/v1/profile/index", { method: "POST" })) as IndexResponse;
      setIndexStatus(indexed);
      await refreshPublicationState();
      setProfile((current) => ({
        ...current,
        published_version: indexed.published_version,
        candidate_version: indexed.candidate_version,
        has_published_snapshot: indexed.published_version !== null,
      }));
      setStatus(`Activated profile version ${indexed.indexed_version}.`);
    } catch (err) {
      const maybeError = err as { body?: { detail?: string } };
      setStatus(maybeError.body?.detail || "Indexing failed.");
    } finally {
      setIndexing(false);
    }
  }

  async function activateProfileVersion(version: number) {
    setActivatingVersion(version);
    setStatus("");
    try {
      const indexed = (await api(`/api/v1/profile/versions/${version}/activate`, {
        method: "POST",
      })) as IndexResponse;
      await refreshPublicationState();
      setProfile((current) => ({
        ...current,
        published_version: indexed.published_version,
        candidate_version: indexed.candidate_version,
        has_published_snapshot: true,
      }));
      setStatus(`Activated profile version ${version}.`);
    } catch (err) {
      const maybeError = err as { body?: { detail?: string } };
      setStatus(maybeError.body?.detail || "Activation failed.");
    } finally {
      setActivatingVersion(null);
    }
  }

  async function askIndexedProfile() {
    if (!question.trim()) return;
    setAsking(true);
    setStatus("");
    try {
      setAnswer((await api("/api/v1/ask", {
        method: "POST",
        body: JSON.stringify({ question }),
      })) as AskResponse);
    } catch (err) {
      const maybeError = err as { body?: { detail?: string } };
      setStatus(maybeError.body?.detail || "Question failed.");
    } finally {
      setAsking(false);
    }
  }

  async function runRetrievalDebug() {
    if (!debugQuestion.trim()) return;
    setDebuggingRetrieval(true);
    setStatus("");
    try {
      setRetrievalDebug((await api("/api/v1/profile/retrieval-debug", {
        method: "POST",
        body: JSON.stringify({ question: debugQuestion, limit: debugLimit }),
      })) as RetrievalDebugResponse);
    } catch (err) {
      const maybeError = err as { body?: { detail?: string } };
      setStatus(maybeError.body?.detail || "Retrieval debug failed.");
    } finally {
      setDebuggingRetrieval(false);
    }
  }

  async function runRetrievalEval() {
    setRunningRetrievalEval(true);
    setStatus("");
    try {
      setRetrievalEval((await api("/api/v1/profile/retrieval-eval", { method: "POST" })) as RetrievalEvalResponse);
    } catch (err) {
      const maybeError = err as { body?: { detail?: string } };
      setStatus(maybeError.body?.detail || "Retrieval eval failed.");
    } finally {
      setRunningRetrievalEval(false);
    }
  }

  async function importResume(file: File) {
    setImportingResume(true);
    setResumeImport(null);
    setStatus("");
    setIssues([]);
    try {
      const body = new FormData();
      body.append("file", file);
      const imported = (await api("/api/v1/profile/import-resume", {
        method: "POST",
        body,
      })) as ResumeImportResponse;
      const hydratedImport = hydrateDraft({
        ...profile,
        ...imported.profile,
        owner_id: profile.owner_id,
        personal_topics: [],
        published_version: null,
        candidate_version: null,
        has_published_snapshot: false,
      });
      const merged = mergeImportedProfile(profile, hydratedImport);
      setProfile(merged.profile);
      setResumeImport({
        filename: imported.filename,
        added: merged.added,
        duplicates: merged.duplicates,
        generated: imported.generated_fields.length,
        warnings: imported.warnings,
      });
      setStatus(`Added ${merged.added} resume record(s); ${merged.duplicates} matching record(s) merged.`);
    } catch (err) {
      const maybeError = err as { body?: { detail?: string } };
      const message = maybeError.body?.detail || "Resume import failed.";
      setIssues([{ field: "resume", message }]);
      setStatus(message);
    } finally {
      setImportingResume(false);
    }
  }

  useEffect(() => {
    void loadProfile();
    void refreshAnalytics();
    void refreshConversations();
    const onHashChange = () => setActiveView(initialView());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function updateItem<T extends SectionName>(section: T, index: number, patch: Partial<ProfileDraft[T][number]>) {
    setProfile((current) => ({
      ...current,
      [section]: current[section].map((item, i) => (i === index ? { ...item, ...patch } : item)),
    }));
  }

  function addItem(section: SectionName) {
    setProfile((current) => ({
      ...current,
      [section]: [...current[section], sectionFactories[section](current[section].length)],
    }));
  }

  function removeItem(section: SectionName, index: number) {
    setProfile((current) => ({
      ...current,
      [section]: current[section].filter((_, i) => i !== index).map((item, i) => ({ ...item, display_order: i })),
    }));
  }

  function reorder(section: SectionName, fromIndex: number, toIndex: number) {
    setProfile((current) => {
      const next = [...current[section]];
      if (fromIndex === toIndex || fromIndex < 0 || toIndex < 0 || fromIndex >= next.length || toIndex >= next.length) {
        return current;
      }
      const [moved] = next.splice(fromIndex, 1);
      next.splice(toIndex, 0, moved);
      return { ...current, [section]: next.map((item, i) => ({ ...item, display_order: i })) };
    });
  }

  async function saveDraft() {
    setSaving(true);
    setStatus("");
    setIssues([]);
    try {
      const saved = (await api("/api/v1/profile/draft", {
        method: "PUT",
        body: JSON.stringify(normalizeForApi(profile)),
      })) as ProfileDraft;
      setProfile(hydrateDraft(saved));
      setStatus("Draft saved.");
    } finally {
      setSaving(false);
    }
  }

  async function publishProfile() {
    const clientIssues = validateProfileForPublication(profile);
    if (clientIssues.length) {
      setIssues(clientIssues);
      setStatus("Publication blocked. Fix the highlighted fields.");
      navigate("profile");
      return;
    }

    setPublishing(true);
    setStatus("");
    setIssues([]);
    try {
      await saveDraft();
      const snapshot = (await api("/api/v1/profile/publish", { method: "POST" })) as PublishedSnapshot;
      setProfile((current) => ({
        ...current,
        candidate_version: snapshot.publication_status === "candidate" ? snapshot.version : null,
        published_version: snapshot.is_active ? snapshot.version : current.published_version,
        has_published_snapshot: snapshot.is_active || current.has_published_snapshot,
      }));
      await refreshPublicationState();
      if (snapshot.is_active) {
        setStatus(`Version ${snapshot.version} is already active; no duplicate was created.`);
        navigate("preview");
      } else {
        setStatus(`Candidate version ${snapshot.version} is ready to index and activate.`);
        navigate("indexing");
      }
    } catch (err) {
      const maybeError = err as { body?: { detail?: { issues?: ApiIssue[] } } };
      const apiIssues = maybeError.body?.detail?.issues;
      if (apiIssues) {
        setIssues(apiIssues);
        setStatus("Publication blocked. Fix the highlighted fields.");
        navigate("profile");
      } else {
        setStatus("Something went wrong.");
      }
    } finally {
      setPublishing(false);
    }
  }

  if (loading) {
    return <main className="dashboard-shell">Loading profile…</main>;
  }

  return (
    <main className="dashboard-shell">
      <aside className="dashboard-nav">
        <div className="dashboard-logo">TAARS</div>
        <nav>
          <NavButton active={activeView === "home"} onClick={() => navigate("home")}>Home</NavButton>
          <NavButton active={activeView === "profile"} onClick={() => navigate("profile")}>Profile builder</NavButton>
          <NavButton active={activeView === "preview"} onClick={() => navigate("preview")}>Published profile</NavButton>
          <NavButton active={activeView === "conversations"} onClick={() => navigate("conversations")}>Conversations</NavButton>
          <NavButton active={activeView === "indexing"} onClick={() => navigate("indexing")}>Indexing</NavButton>
          <NavButton active={activeView === "debug"} onClick={() => navigate("debug")}>Retrieval debug</NavButton>
          <NavButton active={activeView === "account"} onClick={() => navigate("account")}>Account</NavButton>
        </nav>
      </aside>

      <section className="dashboard-main">
        {status && <div className={issues.length ? "banner error" : "banner"}>{status}</div>}

        {activeView === "home" && (
          <HomeView
            profile={profile}
            published={published}
            indexStatus={indexStatus}
            completion={completion}
            missingItems={missingItems}
            analytics={analytics}
            contentGaps={contentGaps}
            analyticsLoading={analyticsLoading}
            analyticsError={analyticsError}
            refreshAnalytics={refreshAnalytics}
            openConversationDrilldown={openConversationDrilldown}
            updateContentGap={updateContentGap}
            focusProfileFromGap={focusProfileFromGap}
            navigate={navigate}
          />
        )}

        {activeView === "profile" && (
          <ProfileBuilderView
            profile={profile}
            errors={errors}
            saving={saving}
            publishing={publishing}
            importingResume={importingResume}
            resumeImport={resumeImport}
            importResume={importResume}
            saveDraft={saveDraft}
            publishProfile={publishProfile}
            setProfile={setProfile}
            focusHint={profileFocusHint}
            clearFocusHint={() => setProfileFocusHint(null)}
            addItem={addItem}
            removeItem={removeItem}
            reorder={reorder}
            updateItem={updateItem}
          />
        )}

        {activeView === "preview" && (
          <PublishedProfileView
            published={published}
            versions={versions}
            activatingVersion={activatingVersion}
            activateProfileVersion={activateProfileVersion}
            navigate={navigate}
          />
        )}

        {activeView === "conversations" && (
          <ConversationsView
            conversations={conversations}
            selectedConversationId={selectedConversationId}
            conversationDetail={conversationDetail}
            loading={conversationsLoading}
            error={conversationsError}
            filter={conversationFilter}
            refreshConversations={refreshConversations}
            clearFilter={() => setConversationFilter({ kind: "all", label: "All conversations" })}
            selectConversation={selectConversation}
          />
        )}

        {activeView === "indexing" && (
          <IndexingView
            published={published}
            indexStatus={indexStatus}
            indexing={indexing}
            question={question}
            asking={asking}
            answer={answer}
            setQuestion={setQuestion}
            indexPublishedProfile={indexPublishedProfile}
            askIndexedProfile={askIndexedProfile}
            navigate={navigate}
          />
        )}

        {activeView === "debug" && (
          <RetrievalDebugView
            question={debugQuestion}
            limit={debugLimit}
            debugging={debuggingRetrieval}
            result={retrievalDebug}
            runningEval={runningRetrievalEval}
            evalResult={retrievalEval}
            setQuestion={setDebugQuestion}
            setLimit={setDebugLimit}
            runRetrievalDebug={runRetrievalDebug}
            runRetrievalEval={runRetrievalEval}
          />
        )}

        {activeView === "account" && (
          <AccountView account={account} setAccount={setAccount} />
        )}
      </section>
    </main>
  );
}

function HomeView({
  profile,
  published,
  indexStatus,
  completion,
  missingItems,
  analytics,
  contentGaps,
  analyticsLoading,
  analyticsError,
  refreshAnalytics,
  openConversationDrilldown,
  updateContentGap,
  focusProfileFromGap,
  navigate,
}: {
  profile: ProfileDraft;
  published: PublishedSnapshot | null;
  indexStatus: IndexStatus | null;
  completion: number;
  missingItems: string[];
  analytics: AnalyticsSummary | null;
  contentGaps: ContentGap[];
  analyticsLoading: boolean;
  analyticsError: string;
  refreshAnalytics: () => Promise<void>;
  openConversationDrilldown: (filter: ConversationFilter) => void;
  updateContentGap: (gapId: string, patch: Partial<Pick<ContentGap, "workflow_status" | "owner_notes">>) => Promise<void>;
  focusProfileFromGap: (gap: ContentGap) => void;
  navigate: (view: ViewName) => void;
}) {
  const totalRecords = sectionCount(profile);
  const indexingLabel = indexStatus?.indexed_version ? `v${indexStatus.indexed_version}` : "Not indexed";
  const indexingDetail = indexStatus?.candidate_version
    ? `Candidate v${indexStatus.candidate_version} is awaiting activation`
    : indexStatus?.is_stale
      ? "Active profile needs to be re-indexed"
      : "Ready for evidenced Q&A";
  return (
    <>
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">Overview</p>
          <h1>Analytics dashboard</h1>
          <p className="muted">Profile readiness, answer quality, topic interest, and content gaps from visitor conversations.</p>
        </div>
        <div className="header-actions">
          <button type="button" onClick={() => navigate("profile")}>Edit profile</button>
          <button className="icon-label-button" type="button" onClick={() => void refreshAnalytics()} disabled={analyticsLoading}>
            <RefreshCw aria-hidden="true" />
            {analyticsLoading ? "Refreshing" : "Refresh"}
          </button>
          <button className="primary" type="button" onClick={() => navigate("preview")}>View published profile</button>
        </div>
      </header>

      <section className="metric-grid">
        <MetricCard label="Profile completeness" value={`${completion}%`} detail={`${missingItems.length} gaps remaining`} />
        <MetricCard label="Published profile" value={published ? `v${published.version}` : "Not published"} detail={published ? new Date(published.published_at).toLocaleString() : "Publish after required fields are complete"} />
        <MetricCard label="Questions" value={analytics ? String(analytics.total_questions) : "—"} detail={analytics ? `${analytics.total_conversations} conversations` : "No analytics yet"} onClick={() => openConversationDrilldown({ kind: "all", label: "All conversations" })} />
        <MetricCard label="Weak answer rate" value={analytics ? formatPercent(analytics.weak_answer_rate) : "—"} detail={analytics ? `${analytics.weak_answer_count} weak answers` : "Needs stored chats"} onClick={() => openConversationDrilldown({ kind: "weak", label: "Weak answers" })} disabled={!analytics?.weak_answer_count} />
        <MetricCard label="Quality score" value={analytics ? formatPercent(analytics.answer_quality_score) : "—"} detail={analytics ? `${analytics.weak_conversation_count} weak conversations` : "Needs stored chats"} onClick={() => openConversationDrilldown({ kind: "weak", label: "Weak conversations" })} disabled={!analytics?.weak_conversation_count} />
      </section>

      <section className="grid two">
        <article className="card">
          <h2>Profile readiness</h2>
          <dl className="detail-list compact-list">
            <div>
              <dt>Canonical records</dt>
              <dd>{totalRecords}</dd>
            </div>
            <div>
              <dt>Indexing status</dt>
              <dd>{indexingLabel}</dd>
            </div>
          </dl>
          <p className="muted">{indexStatus?.candidate_version || indexStatus?.indexed_version ? indexingDetail : "Create and activate a candidate next"}</p>
          {missingItems.length ? (
            <ul className="check-list">
              {missingItems.map((item) => <li key={item}>{item}</li>)}
            </ul>
          ) : (
            <p className="muted">No obvious profile gaps in the current draft.</p>
          )}
        </article>

        <article className="card">
          <div className="panel-heading">
            <div>
              <h2>Answer quality</h2>
              <p className="muted">Status mix from stored assistant answers.</p>
            </div>
            <BarChart3 aria-hidden="true" />
          </div>
          {analyticsError && <p className="field-error">{analyticsError}</p>}
          {analytics ? (
            <>
              <div className="status-meter" aria-label="Answer status distribution">
                <span className="supported" style={{ width: `${statusPercent(analytics, "SUPPORTED")}%` }} />
                <span className="partial" style={{ width: `${statusPercent(analytics, "PARTIAL")}%` }} />
                <span className="unanswerable" style={{ width: `${statusPercent(analytics, "UNANSWERABLE")}%` }} />
              </div>
              <dl className="detail-list compact-list">
                <div>
                  <dt>Supported</dt>
                  <dd>{analytics.answer_status_counts.SUPPORTED}</dd>
                </div>
                <div>
                  <dt>Partial</dt>
                  <dd>{analytics.answer_status_counts.PARTIAL}</dd>
                </div>
                <div>
                  <dt>Unanswerable</dt>
                  <dd>{analytics.answer_status_counts.UNANSWERABLE}</dd>
                </div>
                <div>
                  <dt>High-friction sessions</dt>
                  <dd>{analytics.high_friction_conversation_count}</dd>
                </div>
              </dl>
            </>
          ) : (
            <EmptyState title="No answer data yet" detail="Ask a few visitor questions after indexing a profile." />
          )}
        </article>
      </section>

      <section className="grid two">
        <AnalyticsListCard
          title="Top evidence types"
          emptyText="No evidence has been used yet."
          items={(analytics?.top_evidence_source_types ?? []).map((item) => ({
            key: item.source_type,
            title: sourceTypeLabel(item.source_type),
            meta: `${item.usage_count} uses`,
          }))}
        />
        <AnalyticsListCard
          title="Top profile topics"
          emptyText="No supported evidence topics yet."
          items={(analytics?.top_profile_topics ?? []).map((item) => ({
            key: `${item.source_type}:${item.source_id}`,
            title: item.title,
            meta: `${sourceTypeLabel(item.source_type)} · ${item.usage_count} uses`,
            onClick: () => openConversationDrilldown({
              kind: "source",
              sourceId: item.source_id,
              label: item.title,
            }),
          }))}
        />
      </section>

      <section className="card">
        <div className="panel-heading">
          <div>
            <h2>Content gaps</h2>
            <p className="muted">{analytics ? `${analytics.open_content_gap_count} open of ${analytics.content_gap_count} total` : "Missing profile signals from weak answers."}</p>
          </div>
          <AlertTriangle aria-hidden="true" />
        </div>
        {analytics?.content_gap_count ? (
          <button className="icon-label-button" type="button" onClick={() => openConversationDrilldown({ kind: "weak", label: "Weak answers that created gaps" })}>
            <FileSearch aria-hidden="true" />
            Review weak transcripts
          </button>
        ) : null}
        {contentGaps.length ? (
          <div className="gap-list">
            {contentGaps.slice(0, 5).map((gap) => (
              <GapWorkflowCard
                focusProfileFromGap={focusProfileFromGap}
                gap={gap}
                key={gap.id}
                updateContentGap={updateContentGap}
              />
            ))}
          </div>
        ) : (
          <EmptyState title="No content gaps yet" detail="Weak in-scope answers will appear here after visitor conversations." />
        )}
      </section>
    </>
  );
}

function statusPercent(analytics: AnalyticsSummary, status: AskResponse["status"]): number {
  if (!analytics.total_questions) return 0;
  return Math.round((analytics.answer_status_counts[status] / analytics.total_questions) * 100);
}

function AnalyticsListCard({
  title,
  emptyText,
  items,
}: {
  title: string;
  emptyText: string;
  items: { key: string; title: string; meta: string; onClick?: () => void }[];
}) {
  return (
    <article className="card">
      <h2>{title}</h2>
      {items.length ? (
        <div className="analytics-list">
          {items.slice(0, 6).map((item) => (
            <button className="analytics-row" disabled={!item.onClick} key={item.key} onClick={item.onClick} type="button">
              <span>{item.title}</span>
              <strong>{item.meta}</strong>
            </button>
          ))}
        </div>
      ) : (
        <EmptyState title={emptyText} detail="Analytics update as conversations are stored." />
      )}
    </article>
  );
}

function GapWorkflowCard({
  gap,
  updateContentGap,
  focusProfileFromGap,
}: {
  gap: ContentGap;
  updateContentGap: (gapId: string, patch: Partial<Pick<ContentGap, "workflow_status" | "owner_notes">>) => Promise<void>;
  focusProfileFromGap: (gap: ContentGap) => void;
}) {
  const [notes, setNotes] = useState(gap.owner_notes ?? suggestedGapText(gap));
  const [saving, setSaving] = useState(false);
  async function save(patch: Partial<Pick<ContentGap, "workflow_status" | "owner_notes">>) {
    setSaving(true);
    try {
      await updateContentGap(gap.id, patch);
    } finally {
      setSaving(false);
    }
  }

  return (
    <article className="gap-row workflow-gap">
      <div>
        <div className="gap-title-row">
          <h3>{gap.sample_question}</h3>
          <span className="status-pill">{gap.workflow_status}</span>
        </div>
        <p>{gap.inferred_topic}</p>
        <label className="field compact-field">
          <span>Suggested profile detail</span>
          <textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={3} />
        </label>
        <div className="inline-actions">
          <button type="button" onClick={() => focusProfileFromGap(gap)}>Add profile detail</button>
          <button type="button" disabled={saving} onClick={() => void save({ owner_notes: notes, workflow_status: "resolved" })}>Resolve</button>
          <button type="button" disabled={saving} onClick={() => void save({ owner_notes: notes, workflow_status: "ignored" })}>Ignore</button>
          {gap.workflow_status !== "open" && (
            <button type="button" disabled={saving} onClick={() => void save({ workflow_status: "open" })}>Reopen</button>
          )}
        </div>
      </div>
      <div className="gap-meta">
        <span>{gap.answer_status}</span>
        <strong>{gap.occurrence_count}x</strong>
      </div>
    </article>
  );
}

function EmptyState({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="empty-state">
      <strong>{title}</strong>
      <span>{detail}</span>
    </div>
  );
}

function ProfileBuilderView({
  profile,
  errors,
  saving,
  publishing,
  importingResume,
  resumeImport,
  importResume,
  saveDraft,
  publishProfile,
  setProfile,
  focusHint,
  clearFocusHint,
  addItem,
  removeItem,
  reorder,
  updateItem,
}: {
  profile: ProfileDraft;
  errors: Record<string, string>;
  saving: boolean;
  publishing: boolean;
  importingResume: boolean;
  resumeImport: ResumeImportSummary | null;
  importResume: (file: File) => Promise<void>;
  saveDraft: () => Promise<void>;
  publishProfile: () => Promise<void>;
  setProfile: React.Dispatch<React.SetStateAction<ProfileDraft>>;
  focusHint: { section: SectionName; question: string } | null;
  clearFocusHint: () => void;
  addItem: (section: SectionName) => void;
  removeItem: (section: SectionName, index: number) => void;
  reorder: (section: SectionName, fromIndex: number, toIndex: number) => void;
  updateItem: <T extends SectionName>(section: T, index: number, patch: Partial<ProfileDraft[T][number]>) => void;
}) {
  const [collapsedCards, setCollapsedCards] = useState<Record<string, boolean>>({});
  const [draggedCard, setDraggedCard] = useState<{ section: SectionName; index: number } | null>(null);
  const cardKey = (section: SectionName, item: { id?: string }, index: number) => `${section}:${item.id ?? index}`;
  const isCollapsed = (section: SectionName, item: { id?: string }, index: number) => Boolean(collapsedCards[cardKey(section, item, index)]);
  const toggleCard = (section: SectionName, item: { id?: string }, index: number) => {
    const key = cardKey(section, item, index);
    setCollapsedCards((current) => ({ ...current, [key]: !current[key] }));
  };
  const addSectionItem = (section: SectionName) => {
    const items = profile[section];
    const lastIndex = items.length - 1;
    if (lastIndex >= 0) {
      const key = cardKey(section, items[lastIndex], lastIndex);
      setCollapsedCards((current) => ({ ...current, [key]: true }));
    }
    addItem(section);
  };
  const dragProps = (section: SectionName, index: number) => ({
    section,
    index,
    draggedCard,
    setDraggedCard,
    reorder,
  });

  return (
    <>
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">Canonical profile</p>
          <h1>Profile builder</h1>
          <p className="muted">Edit the canonical draft. Publishing creates a stable candidate to index and activate.</p>
        </div>
        <div className="header-actions">
          <button onClick={saveDraft} disabled={saving || publishing} type="button">{saving ? "Saving…" : "Save draft"}</button>
          <button className="primary" onClick={publishProfile} disabled={saving || publishing} type="button">{publishing ? "Publishing…" : "Publish"}</button>
        </div>
      </header>

      {focusHint && (
        <section className="card focus-hint">
          <div>
            <p className="eyebrow">Content gap</p>
            <h2>{sectionTitle(focusHint.section)}</h2>
            <p className="muted">{focusHint.question}</p>
          </div>
          <div className="inline-actions">
            <button className="primary" type="button" onClick={() => addItem(focusHint.section)}>Add record</button>
            <button type="button" onClick={clearFocusHint}>Dismiss</button>
          </div>
        </section>
      )}

      <section className="resume-import">
        <div className="resume-import-header">
          <div className="resume-import-copy">
            <h2>Import resume</h2>
            <p className="muted">PDF or DOCX records are added to this draft for review.</p>
          </div>
          <label className={`resume-upload-button${importingResume ? " loading" : ""}`}>
            {importingResume ? <LoaderCircle className="resume-spinner" aria-hidden="true" /> : <FileUp aria-hidden="true" />}
            <span>{importingResume ? "Ingesting resume" : "Choose resume"}</span>
            <input
              type="file"
              accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              disabled={importingResume}
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void importResume(file);
                event.target.value = "";
              }}
            />
          </label>
        </div>
        {importingResume && (
          <div className="resume-import-progress" role="status" aria-live="polite">
            <LoaderCircle className="resume-spinner" aria-hidden="true" />
            <div>
              <strong>Extracting resume records</strong>
              <span>Reading the document and preparing reviewable profile fields.</span>
            </div>
          </div>
        )}
        {resumeImport && (
          <div className="resume-import-result">
            <strong>{resumeImport.filename}</strong>
            <span>{resumeImport.added} added · {resumeImport.duplicates} matches merged · {resumeImport.generated} AI-generated outcomes</span>
            {resumeImport.warnings.map((warning) => <p key={warning}>{warning}</p>)}
          </div>
        )}
      </section>

      <section className="card">
        <label className="field">
          <span>Owner name</span>
          <input value={profile.owner_name} onChange={(e) => setProfile((current) => ({ ...current, owner_name: e.target.value }))} placeholder="Owner name" />
          {errors.owner_name && <em>{errors.owner_name}</em>}
        </label>
      </section>

      <SectionHeading title="Experiences" description="Roles, companies, dates, summaries, and optional outcomes." onAdd={() => addSectionItem("experiences")} />
      {profile.experiences.map((exp, index) => {
        const collapsed = isCollapsed("experiences", exp, index);
        return (
          <DraggableCard key={exp.id ?? `experience-${index}`} {...dragProps("experiences", index)}>
            <Toolbar title={`Experience ${index + 1}`} subtitle={`${exp.role || "Untitled role"} · ${exp.organization || "No organization"}`} section="experiences" index={index} count={profile.experiences.length} reorder={reorder} remove={removeItem} collapsed={collapsed} onToggle={() => toggleCard("experiences", exp, index)} />
            {!collapsed && (
              <>
                <div className="grid two">
                  <Field label="Organization" value={exp.organization} error={errors[`experiences.${index}.organization`]} onChange={(value) => updateItem("experiences", index, { organization: value })} />
                  <Field label="Role" value={exp.role} error={errors[`experiences.${index}.role`]} onChange={(value) => updateItem("experiences", index, { role: value })} />
                </div>
                <DateFields prefix={`experiences.${index}`} item={exp} errors={errors} onChange={(patch) => updateItem("experiences", index, patch)} />
                <EmphasisControls
                  item={exp}
                  supportsFeatured
                  visibility={exp.visibility}
                  count={profile.experiences.length}
                  onChange={(patch) => updateItem("experiences", index, patch)}
                  onVisibilityChange={(visibility) => updateItem("experiences", index, { visibility })}
                  onDisplayRankChange={(rank) => reorder("experiences", index, rank - 1)}
                />
                <TextArea large label="Resume description" value={exp.summary} error={errors[`experiences.${index}.summary`]} onChange={(value) => updateItem("experiences", index, { summary: value })} />
                <TextArea label="Outcome (optional)" value={exp.outcome} error={errors[`experiences.${index}.outcome`]} onChange={(value) => updateItem("experiences", index, { outcome: value })} />
              </>
            )}
          </DraggableCard>
        );
      })}
      {profile.experiences.length > 0 && <CardAddButton label="Add another experience" onClick={() => addSectionItem("experiences")} />}

      <SectionHeading title="Projects" description="Specific work with problem, contribution, optional outcome, tech, links, and visibility." onAdd={() => addSectionItem("projects")} />
      {profile.projects.map((project, index) => {
        const collapsed = isCollapsed("projects", project, index);
        return (
          <DraggableCard key={project.id ?? `project-${index}`} {...dragProps("projects", index)}>
            <Toolbar title={`Project ${index + 1}`} subtitle={project.name || "Untitled project"} section="projects" index={index} count={profile.projects.length} reorder={reorder} remove={removeItem} collapsed={collapsed} onToggle={() => toggleCard("projects", project, index)} />
            {!collapsed && (
              <>
                <Field label="Project name" value={project.name} error={errors[`projects.${index}.name`]} onChange={(value) => updateItem("projects", index, { name: value })} />
                <DateFields optional prefix={`projects.${index}`} item={project} errors={errors} onChange={(patch) => updateItem("projects", index, patch)} />
                <EmphasisControls
                  item={project}
                  supportsFeatured
                  visibility={project.visibility}
                  count={profile.projects.length}
                  onChange={(patch) => updateItem("projects", index, patch)}
                  onVisibilityChange={(visibility) => updateItem("projects", index, { visibility })}
                  onDisplayRankChange={(rank) => reorder("projects", index, rank - 1)}
                />
                <TextArea large label="Resume description" value={project.summary} error={errors[`projects.${index}.summary`]} onChange={(value) => updateItem("projects", index, { summary: value })} />
                <TextArea label="Problem" value={project.problem} error={errors[`projects.${index}.problem`]} onChange={(value) => updateItem("projects", index, { problem: value })} />
                <TextArea label="Contribution" value={project.contribution} error={errors[`projects.${index}.contribution`]} onChange={(value) => updateItem("projects", index, { contribution: value })} />
                <TextArea label="Outcome (optional)" value={project.outcome} error={errors[`projects.${index}.outcome`]} onChange={(value) => updateItem("projects", index, { outcome: value })} />
                <TextArea label="Measurable impact" value={project.measurable_impact} onChange={(value) => updateItem("projects", index, { measurable_impact: value })} />
                <div className="grid three">
                  <Field label="Technologies" value={project.technologies.join(", ")} onChange={(value) => updateItem("projects", index, { technologies: splitCsv(value) })} />
                  <Field label="Collaborators" value={project.collaborators.join(", ")} onChange={(value) => updateItem("projects", index, { collaborators: splitCsv(value) })} />
                  <Field label="Links" value={project.links.join(", ")} onChange={(value) => updateItem("projects", index, { links: splitCsv(value) })} />
                </div>
              </>
            )}
          </DraggableCard>
        );
      })}
      {profile.projects.length > 0 && <CardAddButton label="Add another project" onClick={() => addSectionItem("projects")} />}

      <SectionHeading title="Skills" description="Canonical skills with category, aliases, context, and evidence. Not a raw keyword dump." onAdd={() => addSectionItem("skills")} />
      {profile.skills.map((skill, index) => {
        const collapsed = isCollapsed("skills", skill, index);
        return (
          <DraggableCard key={skill.id ?? `skill-${index}`} {...dragProps("skills", index)}>
            <Toolbar title={`Skill ${index + 1}`} subtitle={`${skill.name || "Untitled skill"}${skill.category ? ` · ${skill.category}` : ""}`} section="skills" index={index} count={profile.skills.length} reorder={reorder} remove={removeItem} collapsed={collapsed} onToggle={() => toggleCard("skills", skill, index)} />
            {!collapsed && (
              <>
                <div className="grid two">
                  <Field label="Skill name" value={skill.name} error={errors[`skills.${index}.name`]} onChange={(value) => updateItem("skills", index, { name: value })} />
                  <Field label="Category" value={skill.category} onChange={(value) => updateItem("skills", index, { category: value })} />
                </div>
                <Field label="Aliases / search terms" value={skill.aliases.join(", ")} onChange={(value) => updateItem("skills", index, { aliases: splitCsv(value) })} />
                <EmphasisControls
                  item={skill}
                  visibility={skill.visibility}
                  count={profile.skills.length}
                  onChange={(patch) => updateItem("skills", index, patch)}
                  onVisibilityChange={(visibility) => updateItem("skills", index, { visibility })}
                  onDisplayRankChange={(rank) => reorder("skills", index, rank - 1)}
                />
                <TextArea label="Context" value={skill.context} onChange={(value) => updateItem("skills", index, { context: value })} />
                <TextArea label="Evidence" value={skill.evidence} onChange={(value) => updateItem("skills", index, { evidence: value })} />
              </>
            )}
          </DraggableCard>
        );
      })}
      {profile.skills.length > 0 && <CardAddButton label="Add another skill" onClick={() => addSectionItem("skills")} />}

      <SectionHeading title="Education" description="Education records with required dates and optional outcomes." onAdd={() => addSectionItem("education")} />
      {profile.education.map((item, index) => {
        const collapsed = isCollapsed("education", item, index);
        return (
          <DraggableCard key={item.id ?? `education-${index}`} {...dragProps("education", index)}>
            <Toolbar title={`Education ${index + 1}`} subtitle={`${item.credential || "Credential"} · ${item.institution || "Institution"}`} section="education" index={index} count={profile.education.length} reorder={reorder} remove={removeItem} collapsed={collapsed} onToggle={() => toggleCard("education", item, index)} />
            {!collapsed && (
              <>
                <div className="grid three">
                  <Field label="Institution" value={item.institution} error={errors[`education.${index}.institution`]} onChange={(value) => updateItem("education", index, { institution: value })} />
                  <Field label="Credential" value={item.credential} error={errors[`education.${index}.credential`]} onChange={(value) => updateItem("education", index, { credential: value })} />
                  <Field label="Field" value={item.field} onChange={(value) => updateItem("education", index, { field: value })} />
                </div>
                <DateFields prefix={`education.${index}`} item={item} errors={errors} onChange={(patch) => updateItem("education", index, patch)} />
                <EmphasisControls
                  item={item}
                  visibility={item.visibility}
                  count={profile.education.length}
                  onChange={(patch) => updateItem("education", index, patch)}
                  onVisibilityChange={(visibility) => updateItem("education", index, { visibility })}
                  onDisplayRankChange={(rank) => reorder("education", index, rank - 1)}
                />
                <TextArea label="Summary" value={item.summary} onChange={(value) => updateItem("education", index, { summary: value })} />
                <TextArea label="Outcome (optional)" value={item.outcome} onChange={(value) => updateItem("education", index, { outcome: value })} />
              </>
            )}
          </DraggableCard>
        );
      })}
      {profile.education.length > 0 && <CardAddButton label="Add another education record" onClick={() => addSectionItem("education")} />}

      <SectionHeading title="Certifications" description="Credentials, issuers, dates, and resume-grounded evidence." onAdd={() => addSectionItem("certifications")} />
      {profile.certifications.map((item, index) => {
        const collapsed = isCollapsed("certifications", item, index);
        return (
          <DraggableCard key={item.id ?? `certification-${index}`} {...dragProps("certifications", index)}>
            <Toolbar title={`Certification ${index + 1}`} subtitle={`${item.name || "Untitled certification"}${item.issuer ? ` · ${item.issuer}` : ""}`} section="certifications" index={index} count={profile.certifications.length} reorder={reorder} remove={removeItem} collapsed={collapsed} onToggle={() => toggleCard("certifications", item, index)} />
            {!collapsed && (
              <>
                <div className="grid two">
                  <Field label="Certification name" value={item.name} error={errors[`certifications.${index}.name`]} onChange={(value) => updateItem("certifications", index, { name: value })} />
                  <Field label="Issuer" value={item.issuer} error={errors[`certifications.${index}.issuer`]} onChange={(value) => updateItem("certifications", index, { issuer: value })} />
                </div>
                <div className="grid two">
                  <label className="field">
                    <span>Issue date</span>
                    <input
                      type="month"
                      min="1900-01"
                      value={toMonthValue(item.issue_month, item.issue_year)}
                      onChange={(event) => {
                        const date = monthValuePatch(event.target.value);
                        updateItem("certifications", index, { issue_month: date.month, issue_year: date.year });
                      }}
                    />
                  </label>
                  <label className="field">
                    <span>Expiration date</span>
                    <input
                      type="month"
                      min="1900-01"
                      value={toMonthValue(item.expiration_month, item.expiration_year)}
                      onChange={(event) => {
                        const date = monthValuePatch(event.target.value);
                        updateItem("certifications", index, { expiration_month: date.month, expiration_year: date.year });
                      }}
                    />
                  </label>
                </div>
                <div className="grid two">
                  <Field label="Credential ID" value={item.credential_id} onChange={(value) => updateItem("certifications", index, { credential_id: value })} />
                  <Field label="Credential URL" value={item.credential_url} onChange={(value) => updateItem("certifications", index, { credential_url: value })} />
                </div>
                <EmphasisControls
                  item={item}
                  visibility={item.visibility}
                  count={profile.certifications.length}
                  onChange={(patch) => updateItem("certifications", index, patch)}
                  onVisibilityChange={(visibility) => updateItem("certifications", index, { visibility })}
                  onDisplayRankChange={(rank) => reorder("certifications", index, rank - 1)}
                />
                <TextArea label="Summary" value={item.summary} onChange={(value) => updateItem("certifications", index, { summary: value })} />
                <TextArea label="Evidence" value={item.evidence} onChange={(value) => updateItem("certifications", index, { evidence: value })} />
              </>
            )}
          </DraggableCard>
        );
      })}
      {profile.certifications.length > 0 && <CardAddButton label="Add another certification" onClick={() => addSectionItem("certifications")} />}

      <SectionHeading title="Achievements" description="Awards, launches, recognitions, or notable wins." onAdd={() => addSectionItem("achievements")} />
      {profile.achievements.map((item, index) => {
        const collapsed = isCollapsed("achievements", item, index);
        return (
          <DraggableCard key={item.id ?? `achievement-${index}`} {...dragProps("achievements", index)}>
            <Toolbar title={`Achievement ${index + 1}`} subtitle={item.title || "Untitled achievement"} section="achievements" index={index} count={profile.achievements.length} reorder={reorder} remove={removeItem} collapsed={collapsed} onToggle={() => toggleCard("achievements", item, index)} />
            {!collapsed && (
              <>
                <Field label="Title" value={item.title} error={errors[`achievements.${index}.title`]} onChange={(value) => updateItem("achievements", index, { title: value })} />
                <label className="field">
                  <span>Achievement date</span>
                  <input
                    type="month"
                    min="1900-01"
                    value={toMonthValue(item.month, item.year)}
                    onChange={(e) => {
                      const patch = monthValuePatch(e.target.value);
                      updateItem("achievements", index, { month: patch.month, year: patch.year });
                    }}
                  />
                </label>
                <EmphasisControls
                  item={item}
                  supportsFeatured
                  visibility={item.visibility}
                  count={profile.achievements.length}
                  onChange={(patch) => updateItem("achievements", index, patch)}
                  onVisibilityChange={(visibility) => updateItem("achievements", index, { visibility })}
                  onDisplayRankChange={(rank) => reorder("achievements", index, rank - 1)}
                />
                <TextArea label="Summary" value={item.summary} error={errors[`achievements.${index}.summary`]} onChange={(value) => updateItem("achievements", index, { summary: value })} />
                <TextArea label="Outcome (optional)" value={item.outcome} error={errors[`achievements.${index}.outcome`]} onChange={(value) => updateItem("achievements", index, { outcome: value })} />
              </>
            )}
          </DraggableCard>
        );
      })}
      {profile.achievements.length > 0 && <CardAddButton label="Add another achievement" onClick={() => addSectionItem("achievements")} />}

      <SectionHeading title="Approved personal topics" description="Only approved topics are copied into the published snapshot." onAdd={() => addSectionItem("personal_topics")} />
      {profile.personal_topics.map((topic, index) => {
        const collapsed = isCollapsed("personal_topics", topic, index);
        return (
          <DraggableCard key={topic.id ?? `topic-${index}`} {...dragProps("personal_topics", index)}>
            <Toolbar title={`Topic ${index + 1}`} subtitle={topic.category || "Uncategorized topic"} section="personal_topics" index={index} count={profile.personal_topics.length} reorder={reorder} remove={removeItem} collapsed={collapsed} onToggle={() => toggleCard("personal_topics", topic, index)} />
            {!collapsed && (
              <>
                <Field label="Category" value={topic.category} error={errors[`personal_topics.${index}.category`]} onChange={(value) => updateItem("personal_topics", index, { category: value })} />
                <TextArea label="Detail" value={topic.detail} error={errors[`personal_topics.${index}.detail`]} onChange={(value) => updateItem("personal_topics", index, { detail: value })} />
                <EmphasisControls
                  item={topic}
                  supportsFeatured
                  approved={topic.approved}
                  count={profile.personal_topics.length}
                  onChange={(patch) => updateItem("personal_topics", index, patch)}
                  onApprovedChange={(approved) => updateItem("personal_topics", index, { approved })}
                  onDisplayRankChange={(rank) => reorder("personal_topics", index, rank - 1)}
                />
              </>
            )}
          </DraggableCard>
        );
      })}
      {profile.personal_topics.length > 0 && <CardAddButton label="Add another personal topic" onClick={() => addSectionItem("personal_topics")} />}
    </>
  );
}

function PublishedProfileView({
  published,
  versions,
  activatingVersion,
  activateProfileVersion,
  navigate,
}: {
  published: PublishedSnapshot | null;
  versions: ProfileVersion[];
  activatingVersion: number | null;
  activateProfileVersion: (version: number) => Promise<void>;
  navigate: (view: ViewName) => void;
}) {
  if (!published) {
    const candidate = versions.find((version) => version.publication_status === "candidate");
    return (
      <>
        <header className="dashboard-header">
          <div>
            <p className="eyebrow">Published profile</p>
            <h1>{candidate ? `Candidate v${candidate.version} is awaiting activation` : "No published profile yet"}</h1>
            <p className="muted">
              {candidate
                ? "Index and activate the candidate before it becomes visible to visitors."
                : "Publish the canonical profile to create a stable candidate."}
            </p>
          </div>
          <button className="primary" type="button" onClick={() => navigate(candidate ? "indexing" : "profile")}>
            {candidate ? "Go to indexing" : "Go to profile builder"}
          </button>
        </header>
      </>
    );
  }

  const snapshot = published.snapshot;
  const groupedSkills = (snapshot.skills ?? []).reduce<Record<string, Skill[]>>((groups, skill) => {
    const category = skill.category || "General";
    groups[category] = [...(groups[category] ?? []), skill];
    return groups;
  }, {});

  return (
    <>
      <header className="dashboard-header profile-preview-header">
        <div>
          <p className="eyebrow">Published profile</p>
          <h1>{snapshot.owner_name || "Profile"}</h1>
          <p className="muted">Version {published.version} · {new Date(published.published_at).toLocaleString()}</p>
        </div>
        <button type="button" onClick={() => navigate("profile")}>Edit draft</button>
      </header>

      <section className="profile-preview">
        <PreviewSection title="Experience">
          {(snapshot.experiences ?? []).map((item) => (
            <PreviewItem key={item.id} title={`${item.role} · ${item.organization}`} meta={dateRange(item)}>
              <p>{item.summary}</p>
              <p className="outcome">Outcome: {item.outcome}</p>
            </PreviewItem>
          ))}
        </PreviewSection>

        <PreviewSection title="Featured projects">
          {(snapshot.projects ?? []).map((item) => (
            <PreviewItem key={item.id} title={item.name} meta={dateRange(item)}>
              <p>{item.summary || [item.problem, item.contribution].filter(Boolean).join(" ")}</p>
              <p className="outcome">Outcome: {item.outcome}</p>
              {item.technologies?.length ? <div className="tag-row">{item.technologies.map((tech) => <span key={tech}>{tech}</span>)}</div> : null}
            </PreviewItem>
          ))}
        </PreviewSection>

        <PreviewSection title="Skills">
          <div className="skill-groups">
            {Object.entries(groupedSkills).map(([category, skills]) => (
              <div className="skill-group" key={category}>
                <h3>{category}</h3>
                <div className="tag-row">{skills.map((skill) => <span key={skill.id}>{skill.name}</span>)}</div>
              </div>
            ))}
          </div>
        </PreviewSection>

        <PreviewSection title="Education">
          {(snapshot.education ?? []).map((item) => (
            <PreviewItem key={item.id} title={`${item.credential} ${item.field ? `· ${item.field}` : ""}`} meta={`${item.institution} · ${dateRange(item)}`}>
              {item.summary && <p>{item.summary}</p>}
              {item.outcome && <p className="outcome">Outcome: {item.outcome}</p>}
            </PreviewItem>
          ))}
        </PreviewSection>

        <PreviewSection title="Certifications">
          {(snapshot.certifications ?? []).map((item) => (
            <PreviewItem
              key={item.id}
              title={item.name}
              meta={[item.issuer, toMonthValue(item.issue_month, item.issue_year)].filter(Boolean).join(" · ")}
            >
              {item.summary && <p>{item.summary}</p>}
              {item.evidence && <p className="outcome">Evidence: {item.evidence}</p>}
            </PreviewItem>
          ))}
        </PreviewSection>

        <PreviewSection title="Achievements">
          {(snapshot.achievements ?? []).map((item) => (
            <PreviewItem key={item.id} title={item.title} meta={item.year ? `${item.month || ""}/${item.year}` : undefined}>
              <p>{item.summary}</p>
              <p className="outcome">Outcome: {item.outcome}</p>
            </PreviewItem>
          ))}
        </PreviewSection>

        <PreviewSection title="Personal topics">
          {(snapshot.personal_topics ?? []).map((topic) => (
            <PreviewItem key={topic.id} title={topic.category}>
              <p>{topic.detail}</p>
            </PreviewItem>
          ))}
        </PreviewSection>
      </section>

      <details className="card snapshot-debug">
        <summary>View raw snapshot JSON</summary>
        <pre>{JSON.stringify(snapshot, null, 2)}</pre>
      </details>

      <section className="card version-history">
        <h2>Version history</h2>
        <p className="muted">Activating an older version rebuilds its index before switching visitor traffic.</p>
        <div className="version-list">
          {versions.map((version) => (
            <div className="version-row" key={version.version}>
              <div>
                <strong>Version {version.version}</strong>
                <span>{version.publication_status} · {new Date(version.published_at).toLocaleString()}</span>
              </div>
              {!version.is_active && (
                <button
                  type="button"
                  disabled={activatingVersion !== null}
                  onClick={() => activateProfileVersion(version.version)}
                >
                  {activatingVersion === version.version
                    ? "Activating…"
                    : version.publication_status === "candidate"
                      ? "Index and activate"
                      : "Roll back"}
                </button>
              )}
            </div>
          ))}
        </div>
      </section>
    </>
  );
}

function ConversationsView({
  conversations,
  selectedConversationId,
  conversationDetail,
  loading,
  error,
  filter,
  refreshConversations,
  clearFilter,
  selectConversation,
}: {
  conversations: ConversationSummary[];
  selectedConversationId: string | null;
  conversationDetail: ConversationDetail | null;
  loading: boolean;
  error: string;
  filter: ConversationFilter;
  refreshConversations: () => Promise<void>;
  clearFilter: () => void;
  selectConversation: (conversationId: string) => Promise<void>;
}) {
  const filteredConversations = conversations.filter((conversation) => {
    if (filter.kind === "all") return true;
    if (filter.kind === "weak") {
      return Boolean(conversation.answer_status_counts.PARTIAL || conversation.answer_status_counts.UNANSWERABLE);
    }
    return conversation.evidence_source_ids.includes(filter.sourceId);
  });

  return (
    <>
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">Conversations</p>
          <h1>Conversation transcripts</h1>
          <p className="muted">Inspect stored visitor sessions, answer status, profile evidence, and retrieval provenance.</p>
        </div>
        <div className="header-actions">
          {filter.kind !== "all" && <button type="button" onClick={clearFilter}>Clear filter</button>}
          <button className="icon-label-button" type="button" onClick={() => void refreshConversations()} disabled={loading}>
            <RefreshCw aria-hidden="true" />
            {loading ? "Refreshing" : "Refresh"}
          </button>
        </div>
      </header>

      {error && <div className="banner error">{error}</div>}
      {filter.kind !== "all" && <div className="banner">Filtered: {filter.label}</div>}

      <section className="conversation-layout">
        <aside className="card conversation-list-panel">
          <h2>Recent sessions</h2>
          {filteredConversations.length ? (
            <div className="conversation-list">
              {filteredConversations.map((conversation) => (
                <button
                  className={conversation.id === selectedConversationId ? "conversation-row active" : "conversation-row"}
                  key={conversation.id}
                  type="button"
                  onClick={() => void selectConversation(conversation.id)}
                >
                  <span>{conversation.latest_question || "No question stored"}</span>
                  <em>{conversation.session_id} · {conversation.message_count} messages</em>
                  <strong>{conversationStatusLabel(conversation)}</strong>
                </button>
              ))}
            </div>
          ) : (
            <EmptyState title="No matching conversations" detail="Clear the filter or refresh after more visitor sessions." />
          )}
        </aside>

        <section className="card transcript-panel">
          {conversationDetail ? (
            <>
              <div className="panel-heading">
                <div>
                  <h2>Session {conversationDetail.session_id}</h2>
                  <p className="muted">{new Date(conversationDetail.started_at).toLocaleString()} · {conversationDetail.message_count} messages</p>
                </div>
                <span className="status-pill">{conversationStatusLabel(conversationDetail)}</span>
              </div>
              <div className="transcript-list">
                {conversationDetail.messages.map((message) => (
                  <article className={`transcript-message ${message.role}`} key={message.id}>
                    <div className="message-heading">
                      <strong>{message.role === "user" ? "Visitor" : "Assistant"}</strong>
                      <span>{new Date(message.created_at).toLocaleTimeString()}</span>
                    </div>
                    <p>{message.content}</p>
                    {message.role === "assistant" && (
                      <div className="message-provenance">
                        <span>{message.answer_status || "No status"}</span>
                        {message.profile_snapshot_version && <span>Profile v{message.profile_snapshot_version}</span>}
                        {message.knowledge_backend && <span>{message.knowledge_backend}</span>}
                      </div>
                    )}
                    {message.unsupported_questions.length > 0 && (
                      <p className="field-error">Unsupported: {message.unsupported_questions.join("; ")}</p>
                    )}
                    {message.evidence.length ? (
                      <div className="evidence-list compact-evidence">
                        {message.evidence.map((evidence) => (
                          <div className="evidence-card" key={`${message.id}:${evidence.source_type}:${evidence.source_id}`}>
                            <h4>{evidence.title}</h4>
                            <code>{sourceTypeLabel(evidence.source_type)} · {evidence.source_id}</code>
                            <p>{evidence.quote}</p>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </article>
                ))}
              </div>
            </>
          ) : (
            <EmptyState title="Select a conversation" detail="Choose a session from the list to inspect its transcript and evidence." />
          )}
        </section>
      </section>
    </>
  );
}

function conversationStatusLabel(conversation: ConversationSummary): string {
  if (conversation.answer_status_counts.UNANSWERABLE) return "Unanswerable";
  if (conversation.answer_status_counts.PARTIAL) return "Partial";
  if (conversation.answer_status_counts.SUPPORTED) return "Supported";
  return "No answers";
}

function RetrievalDebugView({
  question,
  limit,
  debugging,
  result,
  runningEval,
  evalResult,
  setQuestion,
  setLimit,
  runRetrievalDebug,
  runRetrievalEval,
}: {
  question: string;
  limit: number;
  debugging: boolean;
  result: RetrievalDebugResponse | null;
  runningEval: boolean;
  evalResult: RetrievalEvalResponse | null;
  setQuestion: React.Dispatch<React.SetStateAction<string>>;
  setLimit: React.Dispatch<React.SetStateAction<number>>;
  runRetrievalDebug: () => Promise<void>;
  runRetrievalEval: () => Promise<void>;
}) {
  return (
    <>
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">Retrieval debug</p>
          <h1>Inspect evidence ranking</h1>
          <p className="muted">Run a question through the active profile index and inspect scoring before generation.</p>
        </div>
        <div className="header-actions">
          <button className="icon-label-button" type="button" onClick={() => void runRetrievalEval()} disabled={runningEval}>
            <BarChart3 aria-hidden="true" />
            {runningEval ? "Running eval" : "Run eval suite"}
          </button>
          <button className="primary icon-label-button" type="button" onClick={() => void runRetrievalDebug()} disabled={debugging || !question.trim()}>
            <FileSearch aria-hidden="true" />
            {debugging ? "Running" : "Run debug"}
          </button>
        </div>
      </header>

      <section className="card">
        <div className="grid two">
          <label className="field">
            <span>Question</span>
            <input
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") void runRetrievalDebug();
              }}
            />
          </label>
          <label className="field">
            <span>Candidate limit</span>
            <input
              min={1}
              max={25}
              type="number"
              value={limit}
              onChange={(event) => setLimit(Math.max(1, Math.min(25, Number(event.target.value) || 1)))}
            />
          </label>
        </div>
      </section>

      {evalResult && (
        <section className="card">
          <div className="panel-heading">
            <div>
              <h2>Retrieval eval</h2>
              <p className="muted">{evalResult.passed}/{evalResult.total} cases passing from backend/evals/retrieval_cases.json. Pass rate {formatPercent(evalResult.pass_rate)}.</p>
            </div>
            <span className={evalResult.failed ? "status-pill warning" : "status-pill"}>{evalResult.failed ? `${evalResult.failed} failing` : "Passing"}</span>
          </div>
          <div className="eval-list">
            {evalResult.cases.map((item) => (
              <article className={item.passed ? "eval-row passed" : "eval-row failed"} key={item.id}>
                <div>
                  <h3>{item.question}</h3>
                  <p>{categoryLabel(item.category)} · {item.expected_status} expected · {item.actual_status} actual</p>
                  <p className="muted">
                    Top: {item.top_candidate_title || "None"}
                    {item.top_candidate_relevance !== null ? ` · ${scoreLabel(item.top_candidate_relevance)}` : ""}
                  </p>
                </div>
                <strong>{item.passed ? "Pass" : "Fail"}</strong>
              </article>
            ))}
          </div>
          {Object.keys(evalResult.category_results ?? {}).length > 0 && (
            <div className="eval-summary-grid">
              {Object.entries(evalResult.category_results).map(([category, summary]) => (
                <article className="metric-card compact" key={category}>
                  <p>{categoryLabel(category)}</p>
                  <strong>{summary.passed}/{summary.total}</strong>
                  <span>{formatPercent(summary.pass_rate)} pass rate</span>
                </article>
              ))}
            </div>
          )}
          {Object.keys(evalResult.backend_results ?? {}).length > 0 && (
            <div className="backend-eval-grid">
              {Object.entries(evalResult.backend_results).map(([backend, cases]) => {
                const passed = cases.filter((item) => item.passed).length;
                const errored = cases.filter((item) => item.error).length;
                const summary = evalResult.backend_summaries?.[backend];
                return (
                  <article className="metric-card" key={backend}>
                    <p>{backend}</p>
                    <strong>{passed}/{cases.length}</strong>
                    <span>
                      {errored ? `${errored} error${errored === 1 ? "" : "s"}` : cases[0]?.backend_version || "No version"}
                      {summary?.average_latency_ms !== null && summary?.average_latency_ms !== undefined ? ` · ${summary.average_latency_ms} ms avg` : ""}
                    </span>
                    {summary?.categories?.graph_advantage && (
                      <small>Graph advantage: {summary.categories.graph_advantage.passed}/{summary.categories.graph_advantage.total}</small>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      )}

      {result ? (
        <>
          <section className="metric-grid">
            <MetricCard label="Answer status" value={result.answer_status} detail={`Profile v${result.snapshot_version}`} />
            <MetricCard label="Candidates" value={String(result.candidates.length)} detail={`${result.selected_evidence.length} selected`} />
            <MetricCard label="Backend" value={result.knowledge_backend} detail={result.knowledge_backend_version} />
            <MetricCard label="Top relevance" value={result.candidates[0] ? scoreLabel(result.candidates[0].final_relevance) : "—"} detail="Final weighted score" />
          </section>

          <section className="card">
            <div className="panel-heading">
              <div>
                <h2>Planned subquestions</h2>
                <p className="muted">Only allowed subquestions are embedded and sent to retrieval.</p>
              </div>
              <FileSearch aria-hidden="true" />
            </div>
            <div className="subquestion-list">
              {result.planned_subquestions.map((item, index) => (
                <article className={item.allowed ? "subquestion-row allowed" : "subquestion-row blocked"} key={`${item.text}:${index}`}>
                  <div>
                    <h3>{item.text}</h3>
                    <p>{item.reason}</p>
                  </div>
                  <span className={item.allowed ? "status-pill" : "status-pill warning"}>
                    {item.allowed ? "Allowed" : "Blocked"} · {item.domain}
                  </span>
                </article>
              ))}
            </div>
          </section>

          <section className="grid two">
            <TokenCard title="Query terms" terms={result.query_terms} />
            <TokenCard title="Expanded terms" terms={result.expanded_terms} />
          </section>

          {result.unsupported_questions.length > 0 && (
            <section className="card">
              <div className="panel-heading">
                <div>
                  <h2>Unsupported parts</h2>
                  <p className="muted">These subquestions became partial-answer gaps.</p>
                </div>
                <span className="status-pill warning">{result.unsupported_questions.length}</span>
              </div>
              <ul className="check-list">
                {result.unsupported_questions.map((item) => <li key={item}>{item}</li>)}
              </ul>
            </section>
          )}

          <section className="card">
            <div className="panel-heading">
              <div>
                <h2>Ranked candidates</h2>
                <p className="muted">Vector score, lexical overlap, and final relevance from the active retrieval backend.</p>
              </div>
              <span className="status-pill">{result.answer_status}</span>
            </div>
            <div className="debug-candidate-list">
              {result.candidates.map((candidate) => (
                <article className={candidate.selected ? "debug-candidate selected" : "debug-candidate"} key={candidate.chunk_id}>
                  <div className="debug-candidate-header">
                    <div>
                      <h3>#{candidate.rank} {candidate.title}</h3>
                      <p>{sourceTypeLabel(candidate.source_type)} · {candidate.source_id}</p>
                    </div>
                    {candidate.selected && <span className="status-pill">Selected</span>}
                  </div>
                  <div className="score-grid">
                    <MetricCard label="Vector" value={scoreLabel(candidate.vector_score)} detail="Embedding similarity" />
                    <MetricCard label="Lexical" value={scoreLabel(candidate.lexical_overlap)} detail="Term overlap" />
                    <MetricCard label="Final" value={scoreLabel(candidate.final_relevance)} detail="Selection score" />
                  </div>
                  <blockquote>{candidate.quote}</blockquote>
                  {Object.keys(candidate.metadata).length > 0 && (
                    <details className="metadata-debug">
                      <summary>Metadata</summary>
                      <pre>{JSON.stringify(candidate.metadata, null, 2)}</pre>
                    </details>
                  )}
                </article>
              ))}
            </div>
          </section>
        </>
      ) : (
        <section className="card">
          <EmptyState title="No debug run yet" detail="Enter a question and run retrieval debug to inspect evidence ranking." />
        </section>
      )}
    </>
  );
}

function TokenCard({ title, terms }: { title: string; terms: string[] }) {
  return (
    <article className="card">
      <h2>{title}</h2>
      {terms.length ? (
        <div className="tag-row">{terms.map((term) => <span key={term}>{term}</span>)}</div>
      ) : (
        <EmptyState title="No terms" detail="The tokenizer did not produce meaningful terms." />
      )}
    </article>
  );
}

function IndexingView({
  published,
  indexStatus,
  indexing,
  question,
  asking,
  answer,
  setQuestion,
  indexPublishedProfile,
  askIndexedProfile,
  navigate,
}: {
  published: PublishedSnapshot | null;
  indexStatus: IndexStatus | null;
  indexing: boolean;
  question: string;
  asking: boolean;
  answer: AskResponse | null;
  setQuestion: React.Dispatch<React.SetStateAction<string>>;
  indexPublishedProfile: () => Promise<void>;
  askIndexedProfile: () => Promise<void>;
  navigate: (view: ViewName) => void;
}) {
  const canAsk = Boolean(indexStatus?.published_version && indexStatus?.indexed_version && !indexStatus.is_stale);
  const candidateVersion = indexStatus?.candidate_version;
  const canIndex = Boolean(candidateVersion || published);

  return (
    <>
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">Retrieval pipeline</p>
          <h1>Indexing</h1>
          <p className="muted">Build the candidate index, then atomically activate it for visitor answers.</p>
        </div>
        <div className="header-actions">
          <button type="button" onClick={() => navigate("preview")}>View published profile</button>
          <button className="primary" type="button" onClick={indexPublishedProfile} disabled={indexing || !canIndex}>
            {indexing
              ? "Indexing…"
              : candidateVersion
                ? `Index and activate v${candidateVersion}`
                : "Re-index active profile"}
          </button>
        </div>
      </header>

      <section className="metric-grid">
        <MetricCard label="Active version" value={published ? `v${published.version}` : "None"} detail={candidateVersion ? `Candidate v${candidateVersion} is waiting` : published ? new Date(published.published_at).toLocaleString() : "Publish a profile first"} />
        <MetricCard label="Indexed version" value={indexStatus?.indexed_version ? `v${indexStatus.indexed_version}` : "None"} detail={indexStatus?.is_stale ? "Stale; re-index required" : "Matches latest indexed snapshot"} />
        <MetricCard label="Chunks" value={String(indexStatus?.chunk_count ?? 0)} detail="Structured profile chunks" />
        <MetricCard label="Last indexed" value={indexStatus?.indexed_at ? new Date(indexStatus.indexed_at).toLocaleDateString() : "Never"} detail={indexStatus?.indexed_at ? new Date(indexStatus.indexed_at).toLocaleTimeString() : "No index yet"} />
      </section>

      <section className="card">
        <div className="panel-heading">
          <div>
            <h2>Embedding / index health</h2>
            <p className="muted">Requested provider, actual provider, model, fallback state, and backend version.</p>
          </div>
          <FileSearch aria-hidden="true" />
        </div>
        <dl className="detail-list compact-list">
          <div>
            <dt>Requested provider</dt>
            <dd>{indexStatus?.requested_embedding_provider || "Unknown"}</dd>
          </div>
          <div>
            <dt>Actual provider</dt>
            <dd>{indexStatus?.actual_embedding_provider || "Unknown"}</dd>
          </div>
          <div>
            <dt>Model</dt>
            <dd>{indexStatus?.embedding_model || "Not configured"}</dd>
          </div>
          <div>
            <dt>Fallback</dt>
            <dd>{indexStatus?.embedding_fallback_used ? "Used" : "Not used"}</dd>
          </div>
          <div>
            <dt>Backend version</dt>
            <dd>{indexStatus?.indexed_backend_version || "Not indexed"}</dd>
          </div>
          <div>
            <dt>Last error</dt>
            <dd>{indexStatus?.last_embedding_error || "None"}</dd>
          </div>
        </dl>
      </section>

      {!published && !candidateVersion && (
        <section className="card">
          <h2>No published snapshot</h2>
          <p className="muted">Create and publish the profile before indexing.</p>
          <button type="button" onClick={() => navigate("profile")}>Go to profile builder</button>
        </section>
      )}

      <section className="card">
        <h2>Ask one evidenced question</h2>
        <p className="muted">Test the same grounded answer pipeline used by the visitor widget.</p>
        <label className="field">
          <span>Question</span>
          <input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="What backend experience does Amrut have?" />
        </label>
        <button className="primary" type="button" onClick={askIndexedProfile} disabled={!canAsk || asking}>
          {asking ? "Asking…" : "Ask indexed profile"}
        </button>
        {!canAsk && <p className="field-error">Activate a published profile before asking.</p>}

        {answer && (
          <div className="answer-panel">
            <h3>Answer</h3>
            <p>{answer.answer}</p>
            <p className="muted">
              {answer.status} · {answer.evidence.length} evidence item{answer.evidence.length === 1 ? "" : "s"} · Snapshot v{answer.snapshot_version} · {answer.knowledge_backend} {answer.knowledge_backend_version}
            </p>
            {answer.unsupported_questions.length > 0 && (
              <p className="field-error">Unsupported: {answer.unsupported_questions.join("; ")}</p>
            )}
            <h3>Evidence</h3>
            <div className="evidence-list">
              {answer.evidence.map((item) => (
                <article className="evidence-card" key={`${item.source_type}-${item.source_id}`}>
                  <p className="eyebrow">{item.source_type}</p>
                  <h4>{item.title}</h4>
                  <p>{item.quote}</p>
                  <code>{item.source_id}</code>
                </article>
              ))}
            </div>
          </div>
        )}
      </section>
    </>
  );
}

function AccountView({ account, setAccount }: { account: AccountDetails; setAccount: React.Dispatch<React.SetStateAction<AccountDetails>> }) {
  return (
    <>
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">Settings</p>
          <h1>Account</h1>
          <p className="muted">Dummy account and subscription details for now. Billing/auth wiring comes later.</p>
        </div>
      </header>

      <section className="grid two">
        <article className="card">
          <h2>User details</h2>
          <Field label="Name" value={account.name} onChange={(value) => setAccount((current) => ({ ...current, name: value }))} />
          <Field label="Email" value={account.email} onChange={(value) => setAccount((current) => ({ ...current, email: value }))} />
          <Field label="Organization" value={account.organization} onChange={(value) => setAccount((current) => ({ ...current, organization: value }))} />
          <Field label="Timezone" value={account.timezone} onChange={(value) => setAccount((current) => ({ ...current, timezone: value }))} />
        </article>

        <article className="card">
          <h2>Subscription</h2>
          <dl className="detail-list">
            <div><dt>Plan</dt><dd>Founder Sandbox</dd></div>
            <div><dt>Status</dt><dd>Active dummy state</dd></div>
            <div><dt>Widget seats</dt><dd>1 included</dd></div>
            <div><dt>Monthly conversations</dt><dd>500 placeholder limit</dd></div>
            <div><dt>Billing</dt><dd>Stripe not connected yet</dd></div>
          </dl>
        </article>
      </section>
    </>
  );
}

type EmphasisItem = {
  answer_priority: number;
  display_order: number;
  featured?: boolean;
};

const MIN_ANSWER_PRIORITY = 0;
const MAX_ANSWER_PRIORITY = 99;

function priorityValue(value: number | undefined): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

function priorityPatch(value: string): number {
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed)) return MIN_ANSWER_PRIORITY;
  return Math.max(MIN_ANSWER_PRIORITY, Math.min(MAX_ANSWER_PRIORITY, parsed));
}

function displayRankPatch(value: string, count: number): number {
  const parsed = Number.parseInt(value, 10);
  if (!Number.isFinite(parsed)) return 1;
  return Math.max(1, Math.min(count, parsed));
}

function EmphasisControls({
  item,
  supportsFeatured = false,
  visibility,
  approved,
  count,
  onChange,
  onVisibilityChange,
  onApprovedChange,
  onDisplayRankChange,
}: {
  item: EmphasisItem;
  supportsFeatured?: boolean;
  visibility?: Visibility;
  approved?: boolean;
  count: number;
  onChange: (patch: Partial<EmphasisItem>) => void;
  onVisibilityChange?: (visibility: Visibility) => void;
  onApprovedChange?: (approved: boolean) => void;
  onDisplayRankChange: (rank: number) => void;
}) {
  return (
    <div className="emphasis-controls">
      {supportsFeatured && (
        <label className="checkbox">
          <input
            type="checkbox"
            checked={Boolean(item.featured)}
            onChange={(event) => onChange({ featured: event.target.checked })}
          />
          Featured
        </label>
      )}
      {onApprovedChange && (
        <label className="checkbox">
          <input
            type="checkbox"
            checked={Boolean(approved)}
            onChange={(event) => onApprovedChange(event.target.checked)}
          />
          Approved for publication
        </label>
      )}
      {onVisibilityChange && visibility && (
        <label className="field compact">
          <span>Visibility</span>
          <select value={visibility} onChange={(event) => onVisibilityChange(event.target.value as Visibility)}>
            <option value="public">Public</option>
            <option value="private">Private</option>
          </select>
        </label>
      )}
      <label className="field compact">
        <span>Answer priority</span>
        <input
          type="number"
          min={MIN_ANSWER_PRIORITY}
          max={MAX_ANSWER_PRIORITY}
          value={priorityValue(item.answer_priority)}
          onChange={(event) => onChange({ answer_priority: priorityPatch(event.target.value) })}
        />
      </label>
      <label className="field compact">
        <span>Display rank</span>
        <input
          type="number"
          min="1"
          max={count}
          value={item.display_order + 1}
          onChange={(event) => onDisplayRankChange(displayRankPatch(event.target.value, count))}
        />
      </label>
    </div>
  );
}

function DateFields({
  prefix,
  item,
  onChange,
  errors,
  optional = false,
}: {
  prefix: string;
  item: { start_month: NumberField; start_year: NumberField; end_month: NumberField; end_year: NumberField; is_current: boolean };
  onChange: (patch: Partial<typeof item>) => void;
  errors: Record<string, string>;
  optional?: boolean;
}) {
  const hasBackwardsRange = isDateRangeBackwards(item);
  return (
    <>
      <div className="grid two">
        <label className="field">
          <span>{optional ? "Start date (optional)" : "Start date"}</span>
          <input
            type="month"
            min="1900-01"
            value={toMonthValue(item.start_month, item.start_year)}
            onChange={(e) => {
              const patch = monthValuePatch(e.target.value);
              onChange({ start_month: patch.month, start_year: patch.year });
            }}
            aria-invalid={Boolean(errors[`${prefix}.start`])}
          />
        </label>
        <label className="field">
          <span>{optional ? "End date (optional)" : "End date"}</span>
          <input
            type="month"
            min="1900-01"
            value={toMonthValue(item.end_month, item.end_year)}
            disabled={item.is_current}
            onChange={(e) => {
              const patch = monthValuePatch(e.target.value);
              onChange({ end_month: patch.month, end_year: patch.year });
            }}
            aria-invalid={Boolean(errors[`${prefix}.end`] || hasBackwardsRange)}
          />
        </label>
      </div>
      {(errors[`${prefix}.start`] || errors[`${prefix}.end`] || hasBackwardsRange) && (
        <p className="field-error">
          {errors[`${prefix}.start`] || errors[`${prefix}.end`] || "End date cannot be before start date."}
        </p>
      )}
      <label className="checkbox">
        <input type="checkbox" checked={item.is_current} onChange={(e) => onChange({ is_current: e.target.checked, end_month: "", end_year: "" })} />
        Current
      </label>
    </>
  );
}

function SectionHeading({ title, description, onAdd }: { title: string; description: string; onAdd: () => void }) {
  return (
    <section className="section-heading">
      <div>
        <h2>{title}</h2>
        <p className="muted">{description}</p>
      </div>
      <button type="button" onClick={onAdd}>Add</button>
    </section>
  );
}

function CardAddButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <div className="card-add-row">
      <button type="button" onClick={onClick}>+ {label}</button>
    </div>
  );
}

function DraggableCard({
  section,
  index,
  draggedCard,
  setDraggedCard,
  reorder,
  children,
}: {
  section: SectionName;
  index: number;
  draggedCard: { section: SectionName; index: number } | null;
  setDraggedCard: React.Dispatch<React.SetStateAction<{ section: SectionName; index: number } | null>>;
  reorder: (section: SectionName, fromIndex: number, toIndex: number) => void;
  children: React.ReactNode;
}) {
  const isDragging = draggedCard?.section === section && draggedCard.index === index;
  const canDrop = draggedCard?.section === section && draggedCard.index !== index;

  return (
    <article
      className={["card", "experience-card", isDragging ? "dragging" : "", canDrop ? "drop-target" : ""].filter(Boolean).join(" ")}
      draggable
      onDragStart={(event) => {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", `${section}:${index}`);
        setDraggedCard({ section, index });
      }}
      onDragOver={(event) => {
        if (canDrop) {
          event.preventDefault();
          event.dataTransfer.dropEffect = "move";
        }
      }}
      onDrop={(event) => {
        event.preventDefault();
        if (draggedCard?.section === section) {
          reorder(section, draggedCard.index, index);
        }
        setDraggedCard(null);
      }}
      onDragEnd={() => setDraggedCard(null)}
    >
      {children}
    </article>
  );
}

function Toolbar({
  title,
  subtitle,
  section,
  index,
  count,
  reorder,
  remove,
  collapsed,
  onToggle,
}: {
  title: string;
  subtitle?: string;
  section: SectionName;
  index: number;
  count: number;
  reorder: (section: SectionName, fromIndex: number, toIndex: number) => void;
  remove: (section: SectionName, index: number) => void;
  collapsed: boolean;
  onToggle: () => void;
}) {
  return (
    <div className="experience-toolbar">
      <span className="drag-handle" aria-label="Drag to reorder" title="Drag to reorder">
        <GripVertical aria-hidden="true" size={20} strokeWidth={2} />
      </span>
      <div className="tile-title">
        <strong>{title}</strong>
        {subtitle && <span>{subtitle}</span>}
      </div>
      <div className="tile-actions">
        <IconButton label={collapsed ? "Expand" : "Collapse"} onClick={onToggle}>
          {collapsed ? <ChevronDown aria-hidden="true" size={20} strokeWidth={2.2} /> : <ChevronUp aria-hidden="true" size={20} strokeWidth={2.2} />}
        </IconButton>
        <IconButton label="Remove" onClick={() => remove(section, index)} danger>
          <Trash2 aria-hidden="true" size={19} strokeWidth={2} />
        </IconButton>
      </div>
    </div>
  );
}

function IconButton({
  label,
  onClick,
  danger = false,
  children,
}: {
  label: string;
  onClick: () => void;
  danger?: boolean;
  children: React.ReactNode;
}) {
  return (
    <button className={danger ? "icon-button danger" : "icon-button"} type="button" onClick={onClick} aria-label={label} title={label}>
      {children}
    </button>
  );
}

function Field({ label, value, error, onChange }: { label: string; value: string; error?: string; onChange: (value: string) => void }) {
  return (
    <label className="field">
      <span>{label}</span>
      <input value={value} onChange={(e) => onChange(e.target.value)} />
      {error && <em>{error}</em>}
    </label>
  );
}

function TextArea({ label, value, error, large = false, onChange }: { label: string; value: string; error?: string; large?: boolean; onChange: (value: string) => void }) {
  return (
    <label className="field">
      <span>{label}</span>
      <textarea className={large ? "large" : undefined} value={value} onChange={(e) => onChange(e.target.value)} />
      {error && <em>{error}</em>}
    </label>
  );
}

function NavButton({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return <button className={active ? "active nav-button" : "nav-button"} type="button" onClick={onClick}>{children}</button>;
}

function MetricCard({ label, value, detail, onClick, disabled = false }: { label: string; value: string; detail: string; onClick?: () => void; disabled?: boolean }) {
  const content = (
    <>
      <p>{label}</p>
      <strong>{value}</strong>
      <span>{detail}</span>
    </>
  );
  if (onClick) {
    return (
      <button className="metric-card metric-button" type="button" onClick={onClick} disabled={disabled}>
        {content}
      </button>
    );
  }
  return (
    <article className="metric-card">
      {content}
    </article>
  );
}

function likelySectionFromGap(gap: ContentGap): SectionName {
  if (gap.linked_source_type === "experience" || gap.inferred_topic.includes("experience")) return "experiences";
  if (gap.linked_source_type === "project" || gap.inferred_topic.includes("project")) return "projects";
  if (gap.linked_source_type === "skill" || gap.inferred_topic.includes("skill")) return "skills";
  if (gap.linked_source_type === "education" || gap.inferred_topic.includes("education")) return "education";
  if (gap.linked_source_type === "certification" || gap.inferred_topic.includes("certification")) return "certifications";
  if (gap.linked_source_type === "achievement" || gap.inferred_topic.includes("achievement")) return "achievements";
  return "personal_topics";
}

function suggestedGapText(gap: ContentGap): string {
  const sourceHint = gap.linked_source_type ? ` for ${sourceTypeLabel(gap.linked_source_type)}` : "";
  return `Add profile detail${sourceHint} that answers: ${gap.sample_question}`;
}

function PreviewSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card preview-section">
      <h2>{title}</h2>
      {React.Children.count(children) ? children : <p className="muted">No published records.</p>}
    </section>
  );
}

function PreviewItem({ title, meta, children }: { title: string; meta?: string; children: React.ReactNode }) {
  return (
    <article className="preview-item">
      <div>
        <h3>{title}</h3>
        {meta && <p className="muted">{meta}</p>}
      </div>
      {children}
    </article>
  );
}

function dateRange(item: { start_month?: NumberField | null; start_year?: NumberField | null; end_month?: NumberField | null; end_year?: NumberField | null; is_current?: boolean }) {
  const start = item.start_month && item.start_year ? `${item.start_month}/${item.start_year}` : "Unknown start";
  const end = item.is_current ? "Present" : item.end_month && item.end_year ? `${item.end_month}/${item.end_year}` : "Unknown end";
  return `${start} – ${end}`;
}
