import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useToast } from "@/components/Toast";
import { applyTheme } from "@/hooks/useTheme";
import { ApiError, api } from "@/services/api";
import type { AppState, Job, SavedProject, Scan, Settings } from "@/types";

/** A project's path, or null for this computer. */
export type Target = string | null;

interface AppContextValue {
  app: AppState;
  target: Target;
  setTarget: (target: Target) => void;
  /** The latest scan of the current target. Undefined while it loads. */
  scan: Scan | null | undefined;
  systemScan: Scan | null;
  projectScan: (path: string) => Scan | null | undefined;
  job: Job | null;
  runScan: (target?: Target) => Promise<Scan | null>;
  acceptScan: (scan: Scan) => void;
  updateSettings: (changes: Partial<Settings>) => Promise<void>;
  addProject: (path: string) => Promise<SavedProject>;
  pickProject: () => Promise<{ project: SavedProject | null; available: boolean }>;
  forgetProject: (path: string) => Promise<void>;
  forgetScans: () => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function useApp(): AppContextValue {
  const value = useContext(AppContext);
  if (!value) throw new Error("useApp must be used inside AppProvider");
  return value;
}

const TARGET_KEY = "setupmedic-target";
const POLL_MS = 150;
const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export function AppProvider({ initial, children }: { initial: AppState; children: ReactNode }) {
  const toast = useToast();
  const [app, setApp] = useState(initial);
  const [target, setTargetState] = useState<Target>(() => {
    const saved = sessionStorage.getItem(TARGET_KEY);
    return initial.projects.some((p) => p.path === saved) ? saved : null;
  });
  const [systemScan, setSystemScan] = useState(initial.latest_system_scan);
  const [projectScans, setProjectScans] = useState<Record<string, Scan | null>>({});
  const [job, setJob] = useState<Job | null>(null);
  const scanning = useRef(false);

  const setTarget = useCallback((next: Target) => {
    setTargetState(next);
    if (next) sessionStorage.setItem(TARGET_KEY, next);
    else sessionStorage.removeItem(TARGET_KEY);
  }, []);

  // Loads the last scan of the selected project and of the most recent one.
  const recent = app.projects[0]?.path ?? null;
  const requested = useRef(new Set<string>());
  useEffect(() => {
    for (const path of [target, recent]) {
      if (!path || path in projectScans || requested.current.has(path)) continue;
      requested.current.add(path);
      api
        .latestProjectScan(path)
        .catch(() => null)
        .then((scan) => setProjectScans((all) => (path in all ? all : { ...all, [path]: scan })));
    }
  }, [target, recent, projectScans]);

  const acceptScan = useCallback((scan: Scan) => {
    if (!scan.project) {
      setSystemScan(scan);
      return;
    }
    const { path, name, types, partial_types } = scan.project;
    setProjectScans((all) => ({ ...all, [path]: scan }));
    setApp((state) => ({
      ...state,
      projects: [
        { path, name, types: [...types, ...partial_types], used_at: scan.started_at },
        ...state.projects.filter((p) => p.path !== path),
      ],
    }));
  }, []);

  const runScan = useCallback(
    async (requested?: Target) => {
      if (scanning.current) return null;
      scanning.current = true;
      const path = requested === undefined ? target : requested;
      // Shown before the server answers, so nothing can be started in between.
      setJob({
        id: "",
        kind: path ? "project" : "system",
        project_path: path,
        state: "running",
        message: "Starting",
        completed: 0,
        total: 1,
        scan: null,
        error: null,
      });
      try {
        let current = await api.startScan(path);
        setJob(current);
        while (current.state === "running") {
          await wait(POLL_MS);
          current = await api.job(current.id);
          setJob(current);
        }
        if (current.state === "failed" || !current.scan) throw new ApiError(current.error ?? "The scan failed.", 500);
        acceptScan(current.scan);
        return current.scan;
      } catch (error) {
        toast({ tone: "bad", message: error instanceof Error ? error.message : "The scan failed." });
        return null;
      } finally {
        setJob(null);
        scanning.current = false;
      }
    },
    [target, acceptScan, toast],
  );

  const updateSettings = useCallback(
    async (changes: Partial<Settings>) => {
      let previous: Settings | null = null;
      setApp((state) => {
        previous ??= state.settings;
        return { ...state, settings: { ...state.settings, ...changes } };
      });
      try {
        const settings = await api.updateSettings(changes);
        setApp((state) => ({ ...state, settings }));
      } catch (error) {
        const restore = previous;
        if (restore) setApp((state) => ({ ...state, settings: restore }));
        toast({ tone: "bad", message: error instanceof Error ? error.message : "That setting wasn't saved." });
      }
    },
    [toast],
  );

  const remember = useCallback((project: SavedProject) => {
    setApp((state) => ({
      ...state,
      projects: [project, ...state.projects.filter((p) => p.path !== project.path)],
    }));
  }, []);

  const addProject = useCallback(
    async (path: string) => {
      const project = await api.addProject(path);
      remember(project);
      return project;
    },
    [remember],
  );

  const pickProject = useCallback(async () => {
    const result = await api.pickProject();
    if (result.project) remember(result.project);
    return result;
  }, [remember]);

  const forgetProject = useCallback(
    async (path: string) => {
      await api.forgetProject(path);
      setApp((state) => ({ ...state, projects: state.projects.filter((p) => p.path !== path) }));
      if (target === path) setTarget(null);
    },
    [target, setTarget],
  );

  const forgetScans = useCallback(() => {
    setSystemScan(null);
    setProjectScans((all) => Object.fromEntries(Object.keys(all).map((path) => [path, null])));
  }, []);

  useEffect(() => applyTheme(app.settings.theme), [app.settings.theme]);

  const launched = useRef(false);
  useEffect(() => {
    if (launched.current) return;
    launched.current = true;
    if (initial.settings.scan_on_launch && initial.settings.onboarding_complete) void runScan(null);
  }, [initial, runScan]);

  const value = useMemo<AppContextValue>(
    () => ({
      app,
      target,
      setTarget,
      scan: target ? projectScans[target] : systemScan,
      systemScan,
      projectScan: (path) => projectScans[path],
      job,
      runScan,
      acceptScan,
      updateSettings,
      addProject,
      pickProject,
      forgetProject,
      forgetScans,
    }),
    [
      app,
      target,
      setTarget,
      projectScans,
      systemScan,
      job,
      runScan,
      acceptScan,
      updateSettings,
      addProject,
      pickProject,
      forgetProject,
      forgetScans,
    ],
  );
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}
