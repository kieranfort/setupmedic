import { type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { AddProject } from "@/components/AddProject";
import { CommandPalette } from "@/components/CommandPalette";
import { ShortcutsHelp } from "@/components/ShortcutsHelp";
import { ToastProvider } from "@/components/Toast";
import { Button, Loading } from "@/components/ui";
import { AppProvider, useApp } from "@/hooks/useApp";
import { useAsync } from "@/hooks/useAsync";
import { navigate, type Page, useRoute } from "@/hooks/useRoute";
import { useShortcuts } from "@/hooks/useShortcuts";
import { navigation, Sidebar } from "@/layouts/Sidebar";
import { Toolbar } from "@/layouts/Toolbar";
import { Diagnostics } from "@/pages/Diagnostics";
import { Environment } from "@/pages/Environment";
import { Explain } from "@/pages/Explain";
import { Fixes } from "@/pages/Fixes";
import { History } from "@/pages/History";
import { Onboarding } from "@/pages/Onboarding";
import { Overview } from "@/pages/Overview";
import { Projects } from "@/pages/Projects";
import { SettingsPage } from "@/pages/Settings";
import { api } from "@/services/api";
import type { SavedProject } from "@/types";

type Overlay = "add-project" | "palette" | "shortcuts" | null;

function Shell() {
  const { app, setTarget, runScan } = useApp();
  const { page, item } = useRoute();
  const [overlay, setOverlay] = useState<Overlay>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const main = useRef<HTMLElement>(null);
  const addProject = useCallback(() => setOverlay("add-project"), []);
  const close = useCallback(() => setOverlay(null), []);
  const onboarding = !app.settings.onboarding_complete;

  const added = (project: SavedProject) => {
    setTarget(project.path);
    navigate("projects", project.path);
    void runScan(project.path);
  };

  const ready = (action: () => void) => () => {
    if (!onboarding) action();
  };
  const search = { "mod+k": ready(() => setOverlay((open) => (open === "palette" ? null : open ?? "palette"))) };
  const singleKeys = {
    "?": ready(() => setOverlay("shortcuts")),
    r: ready(() => void runScan()),
    e: ready(() => navigate("explain")),
    "/": ready(() => document.querySelector<HTMLElement>("main [data-search]")?.focus()),
    ...Object.fromEntries(navigation.map(({ page: to }, i) => [String(i + 1), ready(() => navigate(to))])),
  };
  useShortcuts(app.settings.single_key_shortcuts ? { ...search, ...singleKeys } : search);

  useEffect(() => {
    if (main.current) main.current.scrollTop = 0;
    const label = navigation.find((entry) => entry.page === page)?.label;
    document.title = `${label} – SetupMedic`;
  }, [page]);

  const views: Record<Page, () => ReactNode> = {
    overview: () => <Overview onAddProject={addProject} />,
    environment: () => <Environment />,
    projects: () => <Projects path={item} onAddProject={addProject} />,
    diagnostics: () => <Diagnostics item={item} />,
    fixes: () => <Fixes item={item} />,
    history: () => <History item={item} />,
    settings: () => <SettingsPage />,
    explain: () => <Explain />,
  };

  return (
    <>
      {onboarding ? (
        <Onboarding onAddProject={addProject} />
      ) : (
        <div className="flex h-dvh overflow-hidden">
          <a
            href="#main"
            onClick={(event) => {
              event.preventDefault();
              main.current?.focus();
            }}
            className="sr-only z-50 rounded-md bg-raised px-3 py-2 shadow-float focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
          >
            Skip to content
          </a>
          <div className="w-58 shrink-0 border-r border-line bg-sidebar max-lg:hidden">
            <Sidebar />
          </div>
          {menuOpen && <MobileMenu onClose={() => setMenuOpen(false)} />}
          <div className="flex min-w-0 flex-1 flex-col">
            <Toolbar
              onAddProject={addProject}
              onOpenMenu={() => setMenuOpen(true)}
              onOpenPalette={() => setOverlay("palette")}
            />
            <main ref={main} id="main" tabIndex={-1} className="min-h-0 flex-1 overflow-y-auto">
              {views[page]()}
            </main>
          </div>
        </div>
      )}
      {overlay === "add-project" && <AddProject onClose={close} onAdded={added} />}
      {overlay === "palette" && <CommandPalette onClose={close} onAddProject={() => setOverlay("add-project")} />}
      {overlay === "shortcuts" && <ShortcutsHelp onClose={close} />}
    </>
  );
}

function MobileMenu({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    dialog?.focus();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      tabIndex={-1}
      aria-label="Navigation"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onPointerDown={(event) => event.target === event.currentTarget && onClose()}
      className="m-0 h-dvh outline-none max-h-none w-64 bg-sidebar p-0 text-ink shadow-float"
    >
      <Sidebar onNavigate={onClose} />
    </dialog>
  );
}

function Startup() {
  const { data, error, reload } = useAsync("state", api.state);
  if (data) {
    return (
      <AppProvider initial={data}>
        <Shell />
      </AppProvider>
    );
  }
  if (!error)
    return (
      <div className="flex h-dvh items-center justify-center">
        <Loading label="Starting" />
      </div>
    );
  return (
    <main className="mx-auto max-w-md px-6 pt-[20vh]">
      <h1 className="text-xl font-semibold">SetupMedic couldn't start</h1>
      <p className="mt-2 mb-5 text-muted">{error}</p>
      <Button onClick={reload}>Try again</Button>
    </main>
  );
}

export function App() {
  return (
    <ToastProvider>
      <Startup />
    </ToastProvider>
  );
}
