import type {
  AppState,
  CheckInfo,
  ExplainResult,
  Job,
  RepairPlan,
  RepairRecord,
  ReportFormat,
  SavedProject,
  Scan,
  ScanKind,
  ScanSummary,
  Settings,
} from "@/types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function send(path: string, method = "GET", body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      // The server refuses requests without this. Other sites can't add it.
      headers: { "X-DevDoctor": "1", ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("DevSetup Doctor has stopped. Run “devdoctor ui” again in your terminal.", 0);
  }
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => null);
    const message =
      data && typeof data === "object" && "message" in data ? String(data.message) : "Something went wrong.";
    throw new ApiError(message, response.status);
  }
  return response;
}

async function json<T>(path: string, method?: string, body?: unknown): Promise<T> {
  const response = await send(path, method, body);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

const id = encodeURIComponent;

export interface HistoryFilter {
  query?: string;
  kind?: ScanKind | "";
  problemsOnly?: boolean;
  offset?: number;
}

export const HISTORY_PAGE = 50;

export const api = {
  state: () => json<AppState>("/state"),
  checks: () => json<CheckInfo[]>("/checks"),
  updateSettings: (changes: Partial<Settings>) => json<Settings>("/settings", "PATCH", changes),

  projects: () => json<SavedProject[]>("/projects"),
  addProject: (path: string) => json<SavedProject>("/projects", "POST", { path }),
  pickProject: () => json<{ project: SavedProject | null; available: boolean }>("/projects/pick", "POST"),
  forgetProject: (path: string) => json<void>("/projects/forget", "POST", { path }),
  latestProjectScan: (path: string) => json<Scan | null>("/projects/latest-scan", "POST", { path }),

  startScan: (projectPath: string | null) =>
    json<Job>("/scans", "POST", projectPath ? { kind: "project", project_path: projectPath } : { kind: "system" }),
  job: (jobId: string) => json<Job>(`/jobs/${id(jobId)}`),
  scan: (scanId: string) => json<Scan>(`/scans/${id(scanId)}`),
  history: ({ query = "", kind = "", problemsOnly = false, offset = 0 }: HistoryFilter = {}) => {
    const params = new URLSearchParams({ limit: String(HISTORY_PAGE), offset: String(offset) });
    if (query) params.set("query", query);
    if (kind) params.set("kind", kind);
    if (problemsOnly) params.set("problems_only", "true");
    return json<ScanSummary[]>(`/scans?${params}`);
  },
  deleteScan: (scanId: string) => json<void>(`/scans/${id(scanId)}`, "DELETE"),
  clearHistory: () => json<{ message: string }>("/scans", "DELETE"),

  repairPlans: async (scanId: string) => (await json<{ plans: RepairPlan[] }>(`/scans/${id(scanId)}/repairs`)).plans,
  repairs: () => json<RepairRecord[]>("/repairs"),
  applyRepair: (projectPath: string, plan: RepairPlan) =>
    json<{ record: RepairRecord; scan: Scan | null }>("/repairs/apply", "POST", {
      project_path: projectPath,
      plan_id: plan.id,
      fingerprint: plan.fingerprint,
      approved: true,
    }),
  undoRepair: (repairId: string) => json<RepairRecord>(`/repairs/${id(repairId)}/undo`, "POST"),

  explain: (text: string, projectPath: string | null) =>
    json<ExplainResult>("/explain", "POST", { text, project_path: projectPath }),

  report: async (scanId: string, format: ReportFormat, redact: boolean) => {
    const response = await send(`/scans/${id(scanId)}/report?format=${format}&redact=${redact}`);
    const name = /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1];
    return { text: await response.text(), name: name ?? `report.${format}` };
  },
};
