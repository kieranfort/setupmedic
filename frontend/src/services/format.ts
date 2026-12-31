import type { Confidence, SavedProject, Scan, Severity, Status } from "@/types";

export const plural = (count: number, one: string, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;

export function relativeTime(iso: string, now = Date.now()): string {
  const minutes = Math.round((now - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return "Just now";
  if (minutes < 60) return `${plural(minutes, "minute")} ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${plural(hours, "hour")} ago`;
  const days = Math.round(hours / 24);
  if (days < 7) return days === 1 ? "Yesterday" : `${days} days ago`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export const clockTime = (iso: string) =>
  new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });

export function dayLabel(iso: string, now = new Date()): string {
  const date = new Date(iso);
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((midnight(now) - midnight(date)) / 86_400_000);
  if (days === 0) return "Today";
  if (days === 1) return "Yesterday";
  return date.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

export const statusLabels: Record<Status, string> = {
  failed: "Failed",
  warning: "Warning",
  passed: "Passed",
  skipped: "Skipped",
  not_applicable: "Not applicable",
};

export const severityLabels: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
  info: "Minor",
};

export const confidenceLabels: Record<Confidence, string> = {
  confirmed: "Confirmed",
  probable: "Probable cause",
  possible: "Needs a closer look",
};

export const isProblem = (finding: { status: Status }) => finding.status === "failed" || finding.status === "warning";

export const problemCount = (scan: Scan) => scan.counts.failed + scan.counts.warning;

/** A path inside the project, without the part everyone already knows. */
export function insideProject(path: string, project: string | null) {
  const inside = project && path.startsWith(project) ? path.slice(project.length).replace(/^[\\/]/, "") : "";
  return inside || path;
}

/** What the project calls itself, or its folder if it isn't in the list. */
export const projectName = (path: string, projects: SavedProject[]) =>
  projects.find((project) => project.path === path)?.name ?? basename(path);

export const basename = (path: string) => path.split(/[\\/]/).filter(Boolean).at(-1) ?? path;
