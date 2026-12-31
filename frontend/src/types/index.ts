// Mirrors setupmedic/core/models.py and api/schemas.py.

export type Status = "passed" | "warning" | "failed" | "skipped" | "not_applicable";
export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Confidence = "confirmed" | "probable" | "possible";
export type Category = "system" | "path" | "python" | "node" | "git" | "tools" | "project" | "security";
export type ScanKind = "system" | "project";
export type ToolState = "installed" | "not_on_path" | "broken" | "not_found";
export type ToolGroup = "languages" | "python_tools" | "node_tools" | "developer_tools" | "editors";
export type Theme = "system" | "light" | "dark";
export type ReportFormat = "html" | "markdown" | "json";
export type RepairOutcome = "dry_run" | "verified" | "not_verified" | "failed" | "undone";

export interface Evidence {
  label: string;
  value: string;
}

export interface Finding {
  id: string;
  check_id: string;
  category: Category;
  title: string;
  description: string;
  status: Status;
  severity: Severity;
  confidence: Confidence;
  evidence: Evidence[];
  explanation: string;
  recommendation: string;
  docs_url: string | null;
  repair_available: boolean;
}

export interface Counts {
  passed: number;
  warning: number;
  failed: number;
  skipped: number;
  not_applicable: number;
}

export interface Tool {
  id: string;
  name: string;
  group: ToolGroup;
  state: ToolState;
  version: string | null;
  path: string | null;
  locations: { path: string; version: string | null; selected: boolean }[];
  note: string | null;
  homepage: string | null;
}

export interface SystemInfo {
  os: "macos" | "windows" | "linux" | "other";
  os_name: string;
  os_version: string;
  architecture: string;
  shell: string | null;
}

export interface Dependency {
  name: string;
  spec: string;
  group: string;
  source: string;
  installed: string | null;
}

export interface Runtime {
  runtime: string;
  requirement: string;
  source: string;
  actual: string | null;
  satisfied: boolean | null;
}

export interface ProjectInfo {
  name: string;
  path: string;
  types: string[];
  partial_types: string[];
  frameworks: string[];
  package_managers: string[];
  runtimes: Runtime[];
  config_files: { name: string; ecosystem: string; valid: boolean | null; error: string | null }[];
  dependencies: Dependency[];
  subprojects: string[];
}

export interface ProblemGroup {
  topic: string;
  title: string;
  summary: string;
  finding_ids: string[];
}

export interface Scan {
  id: string;
  kind: ScanKind;
  started_at: string;
  finished_at: string;
  duration_ms: number;
  system: SystemInfo;
  tools: Tool[];
  project: ProjectInfo | null;
  findings: Finding[];
  groups: ProblemGroup[];
  counts: Counts;
  network_used: boolean;
}

export interface Settings {
  theme: Theme;
  scan_on_launch: boolean;
  show_passed: boolean;
  disabled_checks: string[];
  command_timeout: number;
  network_checks: boolean;
  redact_reports: boolean;
  history_enabled: boolean;
  history_retention_days: number;
  single_key_shortcuts: boolean;
  onboarding_complete: boolean;
}

export interface SavedProject {
  path: string;
  name: string;
  types: string[];
  used_at: string;
}

export interface AppState {
  version: string;
  system: SystemInfo;
  settings: Settings;
  projects: SavedProject[];
  latest_system_scan: Scan | null;
  can_repair: boolean;
  data_dir: string;
}

export interface CheckInfo {
  id: string;
  title: string;
  category: Category;
  scope: ScanKind;
  network: boolean;
}

export interface Job {
  id: string;
  kind: ScanKind;
  project_path: string | null;
  state: "running" | "done" | "failed";
  message: string;
  completed: number;
  total: number;
  scan: Scan | null;
  error: string | null;
}

export interface FindingRef {
  id: string;
  title: string;
}

export interface ScanSummary {
  id: string;
  kind: ScanKind;
  target: string;
  name: string;
  started_at: string;
  counts: Counts;
  new_findings: FindingRef[];
  resolved_findings: FindingRef[];
}

export interface RepairStep {
  title: string;
  detail: string;
  command: string | null;
}

export interface RepairPlan {
  id: string;
  kind: string;
  title: string;
  problem: string;
  finding_ids: string[];
  explanation: string;
  automatic: boolean;
  actions: {
    type: "command" | "file";
    summary: string;
    command: string[] | null;
    path: string | null;
    diff: string | null;
  }[];
  steps: RepairStep[];
  affected: string[];
  consequences: string;
  reversible: boolean;
  reversibility: string;
  verification: string;
  fingerprint: string;
}

export interface RepairRecord {
  id: string;
  created_at: string;
  plan_id: string;
  title: string;
  project_path: string;
  actions: string[];
  outcome: RepairOutcome;
  message: string;
  verification: Evidence[];
  can_undo: boolean;
  scan_id: string | null;
}

export interface Explanation {
  rule_id: string;
  title: string;
  confidence: Confidence;
  matched: string;
  meaning: string;
  likely_cause: string;
  why: string;
  verify: RepairStep[];
  next_steps: RepairStep[];
  context: Evidence[];
  docs_url: string | null;
}

export interface ExplainResult {
  recognised: boolean;
  message: string;
  explanations: Explanation[];
}
