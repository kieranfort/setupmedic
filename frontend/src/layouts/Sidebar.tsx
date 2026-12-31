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
import { Logo } from "@/components/Logo";
import { cx } from "@/components/ui";
import { href, type Page, useRoute } from "@/hooks/useRoute";

/** In sidebar order, which is also the order of the number keys. */
export const navigation: { page: Page; label: string; icon: LucideIcon }[] = [
  { page: "overview", label: "Overview", icon: LayoutGrid },
  { page: "projects", label: "Projects", icon: FolderClosed },
  { page: "environment", label: "Environment", icon: Boxes },
  { page: "diagnostics", label: "Diagnostics", icon: ListChecks },
  { page: "fixes", label: "Fixes", icon: Wrench },
  { page: "explain", label: "Explain an error", icon: MessageSquareWarning },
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
        "flex h-8 cursor-default items-center gap-2.5 rounded-md px-2.5 transition-colors",
        current ? "bg-selected font-medium" : "text-ink hover:bg-hover",
      )}
    >
      <Icon size={16} strokeWidth={1.9} className={current ? "text-accent" : "text-muted"} aria-hidden />
      {label}
    </a>
  );
}

export function Sidebar({ onNavigate = () => {} }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className="flex h-full flex-col p-3">
      <a
        href={href("overview")}
        onClick={onNavigate}
        className="mb-4 flex h-8 cursor-default items-center gap-2.5 rounded-md px-2"
      >
        <Logo size={24} />
        <span className="font-semibold tracking-[-0.01em]">SetupMedic</span>
      </a>
      <div className="flex flex-1 flex-col gap-0.5">
        {navigation.map((item) => (
          <div key={item.page} className={item.page === "settings" ? "mt-auto" : undefined}>
            <NavLink {...item} onNavigate={onNavigate} />
          </div>
        ))}
      </div>
    </nav>
  );
}
