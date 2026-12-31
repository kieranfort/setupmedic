import {
  Boxes,
  FolderClosed,
  History,
  LayoutGrid,
  ListChecks,
  type LucideIcon,
  MessageSquareWarning,
  Settings,
  Wrench,
} from "lucide-react";
import { ProgressBar } from "@/components/ScanProgress";
import { cx } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { href, type Page, useRoute } from "@/hooks/useRoute";
import { plural, problemCount, relativeTime } from "@/services/format";

export const navigation: { page: Page; label: string; icon: LucideIcon }[] = [
  { page: "overview", label: "Overview", icon: LayoutGrid },
  { page: "environment", label: "Environment", icon: Boxes },
  { page: "projects", label: "Projects", icon: FolderClosed },
  { page: "diagnostics", label: "Diagnostics", icon: ListChecks },
  { page: "fixes", label: "Fixes", icon: Wrench },
  { page: "history", label: "History", icon: History },
  { page: "settings", label: "Settings", icon: Settings },
];

function NavLink({ page, label, icon: Icon, onNavigate }: (typeof navigation)[number] & { onNavigate: () => void }) {
  const current = useRoute().page === page;
  return (
    <a
      href={href(page)}
      aria-current={current ? "page" : undefined}
      onClick={onNavigate}
      className={cx(
        "flex h-8 cursor-default items-center gap-2.5 rounded-md px-2.5 transition-colors duration-100",
        current ? "bg-selected font-medium" : "text-ink hover:bg-hover",
      )}
    >
      <Icon size={16} strokeWidth={1.9} className={current ? "text-accent" : "text-muted"} aria-hidden />
      {label}
    </a>
  );
}

function ScanStatus() {
  const { job, scan, target, app } = useApp();
  const name = target ? (app.projects.find((p) => p.path === target)?.name ?? "This project") : "This computer";
  if (job) {
    return (
      <div role="status">
        <p className="truncate font-medium">Scanning</p>
        <p className="mb-2 truncate text-xs text-muted">{job.message}</p>
        <ProgressBar job={job} />
      </div>
    );
  }
  return (
    <div>
      <p className="truncate font-medium">{name}</p>
      <p className="text-xs text-muted">
        {scan
          ? `${problemCount(scan) ? plural(problemCount(scan), "problem") : "No problems"}, ${relativeTime(scan.started_at).toLowerCase()}`
          : "Not scanned yet"}
      </p>
    </div>
  );
}

export function Sidebar({ onNavigate = () => {} }: { onNavigate?: () => void }) {
  return (
    <div className="flex h-full flex-col p-3">
      <a href={href("overview")} onClick={onNavigate} className="mb-5 flex cursor-default items-center gap-2.5 px-2 pt-2">
        <img src="/icon.svg" alt="" width={24} height={24} />
        <span className="font-semibold tracking-[-0.01em]">DevSetup Doctor</span>
      </a>
      <nav aria-label="Main" className="space-y-0.5">
        {navigation.map((item) => (
          <NavLink key={item.page} {...item} onNavigate={onNavigate} />
        ))}
        <div className="pt-4">
          <NavLink page="explain" label="Explain an error" icon={MessageSquareWarning} onNavigate={onNavigate} />
        </div>
      </nav>
      <div className="mt-auto px-2.5 pt-4 pb-1.5">
        <ScanStatus />
      </div>
    </div>
  );
}
