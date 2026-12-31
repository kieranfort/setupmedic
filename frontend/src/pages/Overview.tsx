import { ArrowRight, FolderOpen, Play, ScanSearch } from "lucide-react";
import type { ReactNode } from "react";
import { StatusIcon } from "@/components/Status";
import { Button, Empty, Facts, Panel, Prose, SectionTitle } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { navigate } from "@/hooks/useRoute";
import { PageLayout } from "@/layouts/PageLayout";
import { isProblem, plural, problemCount, relativeTime } from "@/services/format";
import type { Finding, Scan } from "@/types";

interface Entry {
  name: string;
  path: string | null;
  scan: Scan | null | undefined;
}

function headline(system: Scan | null, project: Entry | undefined): { title: string; description: string } {
  if (project?.scan) {
    const { failed, warning } = project.scan.counts;
    if (failed)
      return {
        title: `${plural(failed, "problem")} could stop ${project.name} from running`,
        description:
          failed === 1
            ? "Fix it first, then diagnose the project again."
            : "Work through them in order. Earlier ones often cause the later ones.",
      };
    if (warning)
      return {
        title: `${project.name} should run, with ${plural(warning, "warning")}`,
        description: "None of the checks failed. The warnings may still cause trouble later.",
      };
    return { title: `No problems found in ${project.name}`, description: "Every check that ran came back clear." };
  }
  if (system) {
    const count = problemCount(system);
    return {
      title: count ? `${plural(count, "thing")} to look at on this computer` : "No problems found on this computer",
      description: "Next, choose a project to find out whether it's ready to run.",
    };
  }
  return { title: "Nothing has been checked yet", description: "Start with this computer, or go straight to a project." };
}

function TotalsRow({ entry, onOpen }: { entry: Entry; onOpen: () => void }) {
  const { scan } = entry;
  const number = (value: number, colour: string) => (
    <td className={`px-3 text-right tabular-nums ${value ? `font-semibold ${colour}` : "text-muted"}`}>{value}</td>
  );
  return (
    <tr className="border-t border-line">
      <th scope="row" className="max-w-0 py-2.5 pr-3 pl-4 text-left font-medium">
        <button type="button" onClick={onOpen} className="-my-2.5 block w-full truncate rounded-sm py-2.5 text-left hover:underline focus-visible:-outline-offset-2">
          {entry.name}
        </button>
      </th>
      {scan ? (
        <>
          {number(scan.counts.failed, "text-bad")}
          {number(scan.counts.warning, "text-warn")}
          {number(scan.counts.passed, "text-ok")}
          <td className="pr-4 pl-3 text-right whitespace-nowrap text-muted max-sm:hidden">
            {relativeTime(scan.started_at)}
          </td>
        </>
      ) : (
        <td colSpan={4} className="pr-4 text-right text-muted">
          {scan === undefined ? "Loading" : "Not scanned yet"}
        </td>
      )}
    </tr>
  );
}

export function Overview({ onAddProject }: { onAddProject: () => void }) {
  const { app, target, systemScan, projectScan, setTarget, runScan, job } = useApp();
  const latest = app.projects.find((p) => p.path === target) ?? app.projects[0];
  const project: Entry | undefined = latest && { ...latest, scan: projectScan(latest.path) };
  const computer: Entry = { name: "This computer", path: null, scan: systemScan };
  const entries = project ? [project, computer] : [computer];
  const { title, description } = headline(systemScan, project);

  const problems = entries.flatMap((entry) =>
    (entry.scan?.findings ?? []).filter(isProblem).map((finding) => ({ entry, finding })),
  );
  problems.sort((a, b) => Number(b.finding.status === "failed") - Number(a.finding.status === "failed"));

  const openFinding = (entry: Entry, finding: Finding) => {
    setTarget(entry.path);
    navigate("diagnostics", finding.id);
  };
  const scan = (path: string | null) => {
    setTarget(path);
    void runScan(path);
  };

  const actions: ReactNode[] = [];
  if (project?.scan && problemCount(project.scan)) {
    actions.push(
      <Button key="fix" variant="primary" icon={ArrowRight} onClick={() => navigate("projects", project.path)}>
        See what to fix
      </Button>,
    );
  } else if (project) {
    actions.push(
      <Button key="diagnose" variant="primary" icon={Play} busy={job !== null} onClick={() => scan(project.path)}>
        Diagnose {project.name}
      </Button>,
    );
  } else if (systemScan) {
    actions.push(
      <Button key="add" variant="primary" icon={FolderOpen} onClick={onAddProject}>
        Choose a project
      </Button>,
    );
  }

  const tool = (id: string) => {
    const found = systemScan?.tools.find((t) => t.id === id);
    if (!found || found.state === "not_found") return "Not installed";
    return found.state === "installed" ? (found.version ?? "Installed") : (found.note ?? "Not working");
  };

  return (
    <PageLayout title={title} description={description} actions={actions}>
      {!systemScan && !project?.scan ? (
        <Panel>
          <Empty
            icon={ScanSearch}
            title="Check this computer"
            action={
              <>
                <Button variant="primary" icon={Play} busy={job !== null} onClick={() => scan(null)}>
                  Scan this computer
                </Button>
                <Button icon={FolderOpen} onClick={onAddProject}>
                  Choose a project
                </Button>
              </>
            }
          >
            Finds your languages and developer tools, and looks for conflicts between them. It takes a few seconds and
            changes nothing.
          </Empty>
        </Panel>
      ) : (
        <div className="grid items-start gap-x-12 gap-y-9 lg:grid-cols-[minmax(0,1fr)_16rem]">
          <div className="min-w-0 space-y-9">
            <Panel className="overflow-hidden">
              <table className="w-full">
                <thead>
                  <tr className="text-muted">
                    <th scope="col" className="w-full py-2 pl-4 text-left font-normal">
                      Checked
                    </th>
                    <th scope="col" className="px-3 text-right font-normal">
                      Failed
                    </th>
                    <th scope="col" className="px-3 text-right font-normal">
                      Warnings
                    </th>
                    <th scope="col" className="px-3 text-right font-normal">
                      Passed
                    </th>
                    <th scope="col" className="pr-4 pl-3 text-right font-normal whitespace-nowrap max-sm:hidden">
                      Last scan
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {entries.map((entry) => (
                    <TotalsRow
                      key={entry.path ?? "computer"}
                      entry={entry}
                      onOpen={() => {
                        setTarget(entry.path);
                        navigate(entry.path ? "projects" : "environment", entry.path);
                      }}
                    />
                  ))}
                </tbody>
              </table>
            </Panel>

            <section>
              <SectionTitle
                aside={
                  problems.length > 6 && (
                    <Button variant="quiet" onClick={() => navigate("diagnostics")}>
                      See all
                    </Button>
                  )
                }
              >
                Needs attention
              </SectionTitle>
              {problems.length ? (
                <ul className="-mx-2.5">
                  {problems.slice(0, 6).map(({ entry, finding }) => (
                    <li key={`${entry.path}-${finding.id}`}>
                      <button
                        type="button"
                        onClick={() => openFinding(entry, finding)}
                        className="flex w-full items-start gap-3 rounded-md px-2.5 py-2 text-left transition-colors hover:bg-hover"
                      >
                        <span className="mt-0.5">
                          <StatusIcon status={finding.status} />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block font-medium">
                            <Prose text={finding.title} />
                          </span>
                          <span className="block text-muted">
                            <Prose text={finding.description} />
                          </span>
                        </span>
                        {entries.length > 1 && (
                          <span className="max-w-32 shrink-0 truncate text-muted max-sm:hidden">{entry.name}</span>
                        )}
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-muted">Nothing needs your attention.</p>
              )}
            </section>
          </div>

          <aside>
            <SectionTitle
              aside={
                <Button variant="quiet" onClick={() => navigate("environment")}>
                  Details
                </Button>
              }
            >
              This computer
            </SectionTitle>
            <Facts
              narrow
              items={[
                { label: app.system.os_name, value: app.system.os_version },
                { label: "Processor", value: app.system.architecture },
                { label: "Shell", value: app.system.shell ?? "Not detected" },
                ...(systemScan
                  ? [
                      { label: "Python", value: tool("python") },
                      { label: "Node.js", value: tool("node") },
                      { label: "Git", value: tool("git") },
                      { label: "Docker", value: tool("docker") },
                    ]
                  : []),
              ]}
            />
          </aside>
        </div>
      )}
    </PageLayout>
  );
}
