import { FolderClosed, FolderPlus, Laptop, type LucideIcon, MessageSquareWarning, Play, Search } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { StatusIcon } from "@/components/Status";
import { cx } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { navigate } from "@/hooks/useRoute";
import { navigation } from "@/layouts/Sidebar";
import { isProblem } from "@/services/format";
import type { Status } from "@/types";

interface Item {
  id: string;
  label: string;
  group: string;
  icon?: LucideIcon;
  status?: Status;
  detail?: string;
  run: () => void;
}

export function CommandPalette({ onClose, onAddProject }: { onClose: () => void; onAddProject: () => void }) {
  const { app, scan, target, setTarget, runScan } = useApp();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const list = useId();

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  const items = useMemo<Item[]>(() => {
    const all: Item[] = [
      { id: "scan", label: target ? "Diagnose this project" : "Scan this computer", group: "Actions", icon: Play, run: () => void runScan() },
      { id: "add", label: "Choose a project…", group: "Actions", icon: FolderPlus, run: onAddProject },
      { id: "explain", label: "Explain an error", group: "Actions", icon: MessageSquareWarning, run: () => navigate("explain") },
      ...navigation.map(({ page, label, icon }) => ({
        id: `page-${page}`,
        label,
        group: "Go to",
        icon,
        run: () => navigate(page),
      })),
      {
        id: "computer",
        label: "This computer",
        group: "Check",
        icon: Laptop,
        run: () => {
          setTarget(null);
          navigate("diagnostics");
        },
      },
      ...app.projects.map((project) => ({
        id: `project-${project.path}`,
        label: project.name,
        detail: project.path,
        group: "Check",
        icon: FolderClosed,
        run: () => {
          setTarget(project.path);
          navigate("projects", project.path);
        },
      })),
      ...(scan?.findings ?? [])
        .filter((finding) => isProblem(finding) || query)
        .map((finding) => ({
          id: `finding-${finding.id}`,
          label: finding.title.replaceAll("`", ""),
          group: "Findings",
          status: finding.status,
          run: () => navigate("diagnostics", finding.id),
        })),
    ];
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    return all.filter((item) => {
      const text = `${item.label} ${item.detail ?? ""}`.toLowerCase();
      return words.every((word) => text.includes(word));
    });
  }, [app.projects, scan, target, query, runScan, onAddProject, setTarget]);

  const choose = (item: Item | undefined) => {
    if (!item) return;
    onClose();
    item.run();
  };
  const move = (index: number) => {
    const next = (index + items.length) % Math.max(1, items.length);
    setActive(next);
    document.getElementById(`${list}-${next}`)?.scrollIntoView({ block: "nearest" });
  };

  return (
    <dialog
      ref={dialog}
      aria-label="Search"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onPointerDown={(event) => event.target === event.currentTarget && onClose()}
      className="mx-auto mt-[14vh] mb-auto w-full max-w-[calc(100vw-2rem)] overflow-hidden rounded-lg bg-raised p-0 text-ink shadow-float sm:max-w-lg"
    >
      <div className="flex items-center gap-2.5 border-b border-line px-4">
        <Search size={16} className="shrink-0 text-muted" aria-hidden />
        <input
          autoFocus
          role="combobox"
          aria-expanded
          aria-controls={list}
          aria-activedescendant={items.length ? `${list}-${active}` : undefined}
          aria-label="Search pages, projects and findings"
          placeholder="Search pages, projects and findings"
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            setActive(0);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown") move(active + 1);
            else if (event.key === "ArrowUp") move(active - 1);
            else if (event.key === "Enter") choose(items[active]);
            else return;
            event.preventDefault();
          }}
          className="h-12 w-full bg-transparent text-lg outline-none placeholder:text-muted"
        />
      </div>
      <div id={list} role="listbox" aria-label="Results" className="max-h-[50vh] overflow-y-auto p-1.5">
        {items.map((item, index) => (
          <div key={item.id}>
            {item.group !== items[index - 1]?.group && (
              <p className="px-2.5 pt-2.5 pb-1 text-xs text-muted" aria-hidden>
                {item.group}
              </p>
            )}
            <div
              id={`${list}-${index}`}
              role="option"
              aria-selected={index === active}
              onPointerMove={() => index !== active && setActive(index)}
              onClick={() => choose(item)}
              className={cx("flex items-center gap-2.5 rounded-md px-2.5 py-1.5", index === active && "bg-selected")}
            >
              {item.icon && <item.icon size={15} className="shrink-0 text-muted" aria-hidden />}
              {item.status && <StatusIcon status={item.status} size={15} />}
              <span className="shrink-0 truncate max-w-full">{item.label}</span>
              {item.detail && <span className="min-w-0 truncate text-xs text-muted">{item.detail}</span>}
            </div>
          </div>
        ))}
        {items.length === 0 && <p className="px-3 py-8 text-center text-muted">Nothing matches “{query}”.</p>}
      </div>
    </dialog>
  );
}
