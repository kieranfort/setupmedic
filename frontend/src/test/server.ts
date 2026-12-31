import { vi } from "vitest";
import type { AppState, Finding, Job, RepairPlan, Scan } from "@/types";

/** A stand-in for the local API, built from the same types as the real one. */

export const PROJECT = "/code/shop";

const system = {
  os: "linux" as const,
  os_name: "Ubuntu",
  os_version: "24.04",
  architecture: "x86_64",
  shell: "bash",
};

export function finding(values: Partial<Finding> & Pick<Finding, "id" | "title">): Finding {
  return {
    check_id: values.id,
    category: "python",
    description: "What was observed.",
    status: "failed",
    severity: "high",
    confidence: "confirmed",
    evidence: [],
    explanation: "Why it matters.",
    recommendation: "What to do.",
    docs_url: null,
    repair_available: false,
    ...values,
  };
}

function scan(id: string, findings: Finding[], values: Partial<Scan> = {}): Scan {
  const count = (status: Finding["status"]) => findings.filter((f) => f.status === status).length;
  return {
    id,
    kind: "system",
    started_at: new Date().toISOString(),
    finished_at: new Date().toISOString(),
    duration_ms: 900,
    system,
    tools: [],
    project: null,
    findings,
    groups: [],
    counts: {
      passed: count("passed"),
      warning: count("warning"),
      failed: count("failed"),
      skipped: count("skipped"),
      not_applicable: count("not_applicable"),
    },
    network_used: false,
    ...values,
  };
}

export const systemScan = scan(
  "scan-system",
  [
    finding({
      id: "node.lifecycle",
      title: "Node.js 18.1.0 is no longer supported",
      category: "node",
      status: "warning",
      severity: "medium",
    }),
    finding({ id: "git.installed", title: "Git is installed", category: "git", status: "passed", severity: "info" }),
  ],
  {
    tools: [
      {
        id: "node",
        name: "Node.js",
        group: "languages",
        state: "installed",
        version: "18.1.0",
        path: "/usr/bin/node",
        locations: [{ path: "/usr/bin/node", version: "18.1.0", selected: true }],
        note: null,
        homepage: "https://nodejs.org/",
      },
      {
        id: "go",
        name: "Go",
        group: "languages",
        state: "not_found",
        version: null,
        path: null,
        locations: [],
        note: null,
        homepage: "https://go.dev/",
      },
    ],
  },
);

const noVenv = finding({
  id: "project.python.venv",
  title: "The project has no virtual environment",
  repair_available: true,
  evidence: [{ label: "Looked for", value: ".venv, venv" }],
});
const noPackages = finding({
  id: "project.node.dependencies",
  title: "The project's packages haven't been installed",
  category: "node",
  repair_available: true,
});
const project = {
  name: "shop",
  path: PROJECT,
  types: ["Python"],
  partial_types: [],
  frameworks: ["Flask"],
  package_managers: ["pip"],
  runtimes: [{ runtime: "Python", requirement: "3.12", source: ".python-version", actual: "3.12.1", satisfied: true }],
  config_files: [{ name: "requirements.txt", ecosystem: "python", valid: true, error: null }],
  dependencies: [{ name: "flask", spec: ">=3", group: "main", source: "requirements.txt", installed: null }],
  subprojects: [],
};
export const projectScan = scan("scan-project", [noVenv, noPackages], {
  kind: "project",
  project,
  groups: [
    { topic: "environment", title: "Isolated environments", summary: "Summary.", finding_ids: [noVenv.id] },
    { topic: "dependencies", title: "Dependencies", summary: "Summary.", finding_ids: [noPackages.id] },
  ],
});
const repairedScan = scan("scan-repaired", [{ ...noVenv, status: "passed", title: "The virtual environment works" }], {
  kind: "project",
  project,
});

const plan = (values: Partial<RepairPlan> & Pick<RepairPlan, "id" | "title" | "finding_ids">): RepairPlan => ({
  kind: "test",
  problem: "The problem.",
  explanation: "What this does.",
  automatic: false,
  actions: [],
  steps: [],
  affected: [],
  consequences: "The effect.",
  reversible: true,
  reversibility: "How to undo it.",
  verification: "How it's checked.",
  fingerprint: "print-1",
  ...values,
});
export const plans = [
  plan({
    id: "venv",
    title: "Create a virtual environment",
    finding_ids: [noVenv.id],
    automatic: true,
    actions: [
      { type: "command", summary: "Create .venv", command: ["python3", "-m", "venv", ".venv"], path: null, diff: null },
    ],
    affected: [".venv"],
  }),
  plan({
    id: "npm",
    title: "Install the Node packages",
    finding_ids: [noPackages.id],
    steps: [{ title: "Install them", detail: "", command: "npm install" }],
  }),
];

export const state = (values: Partial<AppState> = {}): AppState => ({
  version: "0.1.0",
  system,
  settings: {
    theme: "system",
    scan_on_launch: false,
    show_passed: true,
    disabled_checks: [],
    command_timeout: 8,
    network_checks: false,
    redact_reports: true,
    history_enabled: true,
    history_retention_days: 90,
    single_key_shortcuts: true,
    onboarding_complete: true,
  },
  projects: [{ path: PROJECT, name: "shop", types: ["Python"], used_at: new Date().toISOString() }],
  latest_system_scan: systemScan,
  can_repair: true,
  data_dir: "/data",
  ...values,
});

export interface Call {
  method: string;
  path: string;
  body: unknown;
  headers: Record<string, string>;
}

type Reply = unknown | ((call: Call) => unknown);

export class Failure {
  constructor(
    readonly status: number,
    readonly message: string,
  ) {}
}

/** Replaces fetch. Routes are "METHOD /path"; unknown ones fail the request. */
export function serve(initial: AppState, routes: Record<string, Reply> = {}) {
  const calls: Call[] = [];
  const job = (result: Scan): Job => ({
    id: "job",
    kind: result.kind,
    project_path: result.project?.path ?? null,
    state: "done",
    message: "Done",
    completed: 1,
    total: 1,
    scan: result,
    error: null,
  });
  const table: Record<string, Reply> = {
    "GET /state": initial,
    "GET /checks": [],
    "PATCH /settings": ({ body }: Call) => ({ ...initial.settings, ...(body as object) }),
    "POST /projects/latest-scan": projectScan,
    "POST /scans": ({ body }: Call) => job((body as { kind: string }).kind === "system" ? systemScan : projectScan),
    "GET /scans/scan-project/repairs": { plans },
    "GET /scans/scan-system/repairs": { plans: [] },
    "GET /scans/scan-repaired/repairs": { plans: [] },
    "POST /repairs/apply": {
      record: {
        id: "repair",
        created_at: new Date().toISOString(),
        plan_id: "venv",
        title: "Create a virtual environment",
        project_path: PROJECT,
        actions: [],
        outcome: "verified",
        message: "The problem is gone.",
        verification: [{ label: "The virtual environment works", value: "Passed" }],
        can_undo: false,
        scan_id: repairedScan.id,
      },
      scan: repairedScan,
    },
    ...routes,
  };
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const path = url.replace(/^\/api/, "").split("?")[0] ?? "";
    const call: Call = {
      method: init.method ?? "GET",
      path,
      body: init.body ? JSON.parse(String(init.body)) : undefined,
      headers: init.headers as Record<string, string>,
    };
    calls.push(call);
    const reply = table[`${call.method} ${path}`];
    const value = typeof reply === "function" ? reply(call) : reply;
    if (value === undefined) return Response.json({ message: `No route for ${call.method} ${path}` }, { status: 404 });
    if (value instanceof Failure) return Response.json({ message: value.message }, { status: value.status });
    return Response.json(value);
  });
  return calls;
}
