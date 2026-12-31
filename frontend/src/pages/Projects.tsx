import { ChevronRight, FileOutput, FolderClosed, FolderOpen, Play, X } from "lucide-react";
import { useEffect, useState } from "react";
import { ConfirmDialog } from "@/components/Dialog";
import { ExportReport } from "@/components/ExportReport";
import { FindingBody, Seriousness } from "@/components/FindingDetail";
import { CountsLine, StatusIcon } from "@/components/Status";
import { useToast } from "@/components/Toast";
import {
  Button,
  CopyButton,
  cx,
  Empty,
  Facts,
  IconButton,
  Loading,
  Notice,
  Panel,
  PathText,
  Prose,
  SearchInput,
  SectionTitle,
} from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { useAsync } from "@/hooks/useAsync";
import { useRepairs } from "@/hooks/useRepairs";
import { href, navigate } from "@/hooks/useRoute";
import { PageLayout } from "@/layouts/PageLayout";
import { api } from "@/services/api";
import { plural, relativeTime } from "@/services/format";
import type { Dependency, Finding, ProjectInfo, RepairPlan, SavedProject, Scan } from "@/types";

function ProjectList({ onAddProject }: { onAddProject: () => void }) {
  const { app, setTarget, forgetProject } = useApp();
  const toast = useToast();
  const [forgetting, setForgetting] = useState<SavedProject | null>(null);
  // One request gives the last result of every recently scanned project.
  const { data: history } = useAsync("recent-projects", () => api.history({ kind: "project" }));
  const add = (
    <Button variant="primary" icon={FolderOpen} onClick={onAddProject}>
      Choose a project
    </Button>
  );
  if (!app.projects.length) {
    return (
      <PageLayout title="Projects">
        <Panel>
          <Empty icon={FolderClosed} title="Which project won't run?" action={add}>
            Choose its folder. SetupMedic reads its configuration files and checks them against this computer. It
            never runs the project's code.
          </Empty>
        </Panel>
      </PageLayout>
    );
  }
  return (
    <PageLayout title="Projects" actions={add}>
      <Panel className="divide-y divide-line overflow-hidden">
        {app.projects.map((project) => {
          const last = history?.find((scan) => scan.target === project.path);
          return (
          <div key={project.path} className="flex items-center gap-2 pr-3 transition-colors hover:bg-hover">
            <button
              type="button"
              onClick={() => {
                setTarget(project.path);
                navigate("projects", project.path);
              }}
              className="flex min-w-0 flex-1 items-center gap-3 py-3 pl-4 text-left focus-visible:-outline-offset-2"
            >
              <FolderClosed size={17} className="shrink-0 text-muted" aria-hidden />
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{project.name}</span>
                <PathText path={project.path} className="block" />
              </span>
              <span className="w-36 shrink-0 truncate text-muted max-lg:hidden">{project.types.join(", ")}</span>
              <span className="shrink-0 text-right max-sm:hidden">
                {last ? <CountsLine counts={last.counts} /> : <span className="text-muted">Not scanned yet</span>}
                <span className="block text-xs text-muted">{relativeTime(last?.started_at ?? project.used_at)}</span>
              </span>
            </button>
            <IconButton icon={X} label={`Remove ${project.name} from this list`} onClick={() => setForgetting(project)} />
          </div>
          );
        })}
      </Panel>
      {forgetting && (
        <ConfirmDialog
          title={`Remove ${forgetting.name}?`}
          action="Remove"
          onClose={() => setForgetting(null)}
          onConfirm={() =>
            forgetProject(forgetting.path).catch((error: Error) => toast({ tone: "bad", message: error.message }))
          }
        >
          This only removes it from the list. The project's files and its scan history stay where they are.
        </ConfirmDialog>
      )}
    </PageLayout>
  );
}

function FindingRow({
  finding,
  plan,
  open,
  onShowPlan,
}: {
  finding: Finding;
  plan?: RepairPlan;
  open: boolean;
  onShowPlan: (plan: RepairPlan) => void;
}) {
  return (
    <details open={open} className="group border-t border-line first:border-t-0">
      <summary className="flex list-none items-start gap-3 px-4 py-3 transition-colors hover:bg-hover focus-visible:-outline-offset-2">
        <span className="mt-0.5">
          <StatusIcon status={finding.status} />
        </span>
        <span className="min-w-0 flex-1 font-medium">
          <Prose text={finding.title} />
        </span>
        {plan?.automatic && <span className="shrink-0 text-accent max-sm:hidden">Can be done for you</span>}
        <ChevronRight
          size={15}
          className="mt-0.5 shrink-0 text-muted transition-transform group-open:rotate-90"
          aria-hidden
        />
      </summary>
      <div className="pr-4 pb-5 pl-11 max-sm:pl-4">
        <div className="mb-3"><Seriousness finding={finding} /></div>
        <FindingBody finding={finding} plan={plan} onShowPlan={onShowPlan} />
      </div>
    </details>
  );
}

function Results({ scan }: { scan: Scan }) {
  const { planFor } = useRepairs(scan);
  const byId = new Map(scan.findings.map((finding) => [finding.id, finding]));
  if (!scan.groups.length) {
    return (
      <Notice tone="ok">
        No problems were found. {plural(scan.counts.passed, "check")} passed
        {scan.counts.skipped ? `, and ${scan.counts.skipped} couldn't be completed` : ""}. If it still won't run,{" "}
        <a href={href("explain")} className="font-medium underline underline-offset-3">
          paste the error it gives
        </a>
        .
      </Notice>
    );
  }
  const first = scan.groups[0]?.finding_ids[0];
  return (
    <div className="space-y-9">
      {scan.groups.map((group) => (
        <section key={group.topic}>
          <h2 className="text-lg font-semibold">{group.title}</h2>
          <p className="mb-3 text-muted">{group.summary}</p>
          <Panel className="overflow-hidden">
            {group.finding_ids.map((id) => {
              const finding = byId.get(id);
              return (
                finding && (
                  <FindingRow
                    key={`${scan.id}-${id}`}
                    finding={finding}
                    plan={planFor(finding)}
                    open={id === first}
                    onShowPlan={(plan) => navigate("fixes", plan.id)}
                  />
                )
              );
            })}
          </Panel>
        </section>
      ))}
    </div>
  );
}

function Dependencies({ dependencies }: { dependencies: Dependency[] }) {
  const [query, setQuery] = useState("");
  const [all, setAll] = useState(false);
  const matches = dependencies.filter((d) => d.name.toLowerCase().includes(query.trim().toLowerCase()));
  const shown = all || query ? matches : matches.slice(0, 10);
  return (
    <section>
      <SectionTitle
        aside={
          dependencies.length > 10 && (
            <SearchInput label="Find a package" value={query} onChange={setQuery} className="w-48" />
          )
        }
      >
        {plural(dependencies.length, "declared package")}
      </SectionTitle>
      <Panel className="overflow-x-auto">
        <table className="w-full">
          <thead className="text-left text-muted">
            <tr>
              {["Package", "Asked for", "Installed", "Declared in"].map((label, index) => (
                <th key={label} scope="col" className={cx("px-4 py-2 font-normal", index === 3 && "max-sm:hidden")}>
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((d, index) => (
              <tr key={`${d.name}-${d.group}-${index}`} className="border-t border-line">
                <td className="px-4 py-2 font-medium break-all">{d.name}</td>
                <td className="px-4 py-2 break-all">{d.spec || "Any version"}</td>
                <td className={cx("px-4 py-2 tabular-nums", !d.installed && "text-muted")}>
                  {d.installed ?? "Not found"}
                </td>
                <td className="px-4 py-2 text-muted max-sm:hidden">
                  {d.source}
                  {d.group !== "main" && ` (${d.group.replace(/^(group|extra): /, "")})`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!shown.length && <p className="border-t border-line px-4 py-6 text-center text-muted">No package matches.</p>}
      </Panel>
      {!query && matches.length > 10 && (
        <Button variant="quiet" className="mt-2 -ml-3" onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${matches.length}`}
        </Button>
      )}
    </section>
  );
}

function About({ project }: { project: ProjectInfo }) {
  const types = [...project.types, ...project.partial_types.map((type) => `${type} (basic checks only)`)];
  return (
    <section>
      <SectionTitle>About this project</SectionTitle>
      <Facts
        items={[
          { label: "Type", value: types.join(", ") || "Not recognised" },
          ...(project.frameworks.length ? [{ label: "Frameworks", value: project.frameworks.join(", ") }] : []),
          ...(project.package_managers.length
            ? [{ label: "Package managers", value: project.package_managers.join(", ") }]
            : []),
          ...project.runtimes.map((runtime) => ({
            label: runtime.runtime,
            value: (
              <span className="inline-flex flex-wrap items-center gap-x-1.5">
                {runtime.satisfied !== null && (
                  <StatusIcon status={runtime.satisfied ? "passed" : "failed"} size={14} />
                )}
                {runtime.actual ?? "Not found"}
                {runtime.requirement && (
                  <span className="text-muted">
                    ({runtime.source} asks for {runtime.requirement})
                  </span>
                )}
              </span>
            ),
          })),
          {
            label: "Configuration",
            value: project.config_files.length ? (
              <span className="flex flex-wrap gap-x-3 gap-y-0.5">
                {project.config_files.map((file) => (
                  <span key={file.name} className={cx("font-mono text-xs leading-6", file.error && "text-bad")}>
                    {file.name}
                  </span>
                ))}
              </span>
            ) : (
              "None found"
            ),
          },
        ]}
      />
    </section>
  );
}

function Nested({ project }: { project: ProjectInfo }) {
  const { addProject, setTarget, runScan } = useApp();
  const toast = useToast();
  const separator = project.path.includes("\\") ? "\\" : "/";
  const open = async (folder: string) => {
    try {
      const added = await addProject(`${project.path}${separator}${folder.replaceAll("/", separator)}`);
      setTarget(added.path);
      navigate("projects", added.path);
      void runScan(added.path);
    } catch (error) {
      toast({ tone: "bad", message: error instanceof Error ? error.message : "That folder couldn't be opened." });
    }
  };
  return (
    <section>
      <SectionTitle>Projects inside this folder</SectionTitle>
      <Panel className="divide-y divide-line">
        {project.subprojects.map((folder) => (
          <div key={folder} className="flex items-center justify-between gap-4 py-1.5 pr-2 pl-4">
            <span className="min-w-0 truncate font-mono text-xs">{folder}</span>
            <Button variant="quiet" onClick={() => open(folder)}>
              Diagnose
            </Button>
          </div>
        ))}
      </Panel>
    </section>
  );
}

function ProjectDetail({ saved }: { saved: SavedProject }) {
  const { projectScan, runScan, job } = useApp();
  const checking = job?.project_path === saved.path;
  const [exporting, setExporting] = useState(false);
  const scan = projectScan(saved.path);
  const project = scan?.project;
  return (
    <PageLayout
      title={saved.name}
      description={
        <>
          <span className="flex items-center gap-1">
            <span className="min-w-0 font-mono text-xs break-all">{saved.path}</span>
            <CopyButton text={saved.path} label="Copy path" />
          </span>
          {scan && (
            <span className="mt-1 flex flex-wrap items-center gap-x-3">
              <CountsLine counts={scan.counts} />
              <span>Scanned {relativeTime(scan.started_at).toLowerCase()}</span>
            </span>
          )}
        </>
      }
      actions={
        scan && (
          <Button icon={FileOutput} onClick={() => setExporting(true)}>
            Export report
          </Button>
        )
      }
    >
      {scan === undefined && <Loading label="Loading the last scan" />}
      {scan === null && (
        <Panel>
          <Empty
            icon={FolderClosed}
            title={checking ? "Checking the project" : "Find out why it won't run"}
            action={
              checking ? undefined : <Button variant="primary" icon={Play} busy={job !== null} onClick={() => runScan(saved.path)}>
                Diagnose project
              </Button>
            }
          >
            {checking
              ? "The results appear here as soon as they're ready."
              : "Checks the project's configuration, language versions, environment and packages. Nothing is changed."}
          </Empty>
        </Panel>
      )}
      {scan && project && (
        <div className="space-y-10">
          <Results scan={scan} />
          <About project={project} />
          {project.subprojects.length > 0 && <Nested project={project} />}
          {project.dependencies.length > 0 && <Dependencies dependencies={project.dependencies} />}
        </div>
      )}
      {exporting && scan && <ExportReport scan={scan} onClose={() => setExporting(false)} />}
    </PageLayout>
  );
}

export function Projects({ path, onAddProject }: { path: string | null; onAddProject: () => void }) {
  const { app, target, setTarget } = useApp();
  const saved = app.projects.find((project) => project.path === path);
  // Opening a project by link selects it, so the toolbar matches the page.
  useEffect(() => {
    if (saved && saved.path !== target) setTarget(saved.path);
    // Only when the page changes: the toolbar can then select something else.
  }, [saved?.path]);
  return saved ? <ProjectDetail key={saved.path} saved={saved} /> : <ProjectList onAddProject={onAddProject} />;
}

