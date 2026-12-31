import { Boxes, ChevronRight, Play } from "lucide-react";
import { useState } from "react";
import { StatusIcon } from "@/components/Status";
import { Button, CopyButton, cx, DocsLink, Empty, Panel, Prose, SearchInput, SectionTitle } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { navigate } from "@/hooks/useRoute";
import { PageLayout } from "@/layouts/PageLayout";
import { isProblem, relativeTime } from "@/services/format";
import type { Finding, Tool, ToolGroup, ToolState } from "@/types";

const groups: { id: ToolGroup; title: string }[] = [
  { id: "languages", title: "Languages" },
  { id: "python_tools", title: "Python tools" },
  { id: "node_tools", title: "JavaScript package managers" },
  { id: "developer_tools", title: "Developer tools" },
  { id: "editors", title: "Editors" },
];

const states: Record<ToolState, { label: string; colour: string }> = {
  installed: { label: "Installed", colour: "text-ok" },
  not_on_path: { label: "Not on PATH", colour: "text-warn" },
  broken: { label: "Not working", colour: "text-bad" },
  not_found: { label: "Not installed", colour: "text-muted" },
};

/** Findings about a tool have its id as their key, or are about its language. */
const concerns = (finding: Finding, tool: Tool) =>
  isProblem(finding) &&
  (finding.id.endsWith(`:${tool.id}`) || ["lifecycle", "installed"].some((c) => finding.check_id === `${tool.id}.${c}`));

function ToolRow({ tool, problems }: { tool: Tool; problems: Finding[] }) {
  const { setTarget } = useApp();
  const missing = tool.state === "not_found";
  const where = tool.path ?? tool.locations[0]?.path;
  const state = states[tool.state];
  return (
    <details className="group border-t border-line first:border-t-0">
      <summary className="grid list-none grid-cols-[1rem_minmax(7rem,9rem)_minmax(4.5rem,7rem)_minmax(0,1fr)_auto] items-center gap-3 px-4 py-2.5 transition-colors duration-75 hover:bg-hover focus-visible:-outline-offset-2 max-sm:grid-cols-[1rem_minmax(0,1fr)_auto_auto]">
        <ChevronRight
          size={14}
          className="text-muted transition-transform duration-150 group-open:rotate-90"
          aria-hidden
        />
        <span className={cx("font-medium", missing && "text-muted")}>{tool.name}</span>
        <span className="truncate tabular-nums">{tool.version}</span>
        <span className="truncate font-mono text-xs text-muted max-sm:hidden" title={where}>
          {where}
        </span>
        <span className={cx("inline-flex items-center gap-2 whitespace-nowrap", state.colour)}>
          {problems.length > 0 && <StatusIcon status="warning" size={14} />}
          {state.label}
        </span>
      </summary>
      <div className="space-y-4 pr-4 pb-4 pl-11">
        {tool.note && (
          <p>
            <Prose text={tool.note} />
          </p>
        )}
        {missing && !tool.note && (
          <p className="text-muted">It wasn't found on PATH or in the usual install locations.</p>
        )}
        {tool.locations.length > 0 && (
          <ul className="space-y-1">
            {tool.locations.map((location) => (
              <li key={location.path} className="flex items-center gap-3">
                <span className="w-24 shrink-0 text-muted">{location.selected ? "In use" : "Also found"}</span>
                <span className="min-w-0 flex-1 font-mono text-xs break-all">
                  {location.path}
                  {location.version && <span className="text-muted"> ({location.version})</span>}
                </span>
                <CopyButton text={location.path} label={`Copy the path to ${tool.name}`} />
              </li>
            ))}
          </ul>
        )}
        {problems.map((finding) => (
          <div key={finding.id} className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <StatusIcon status={finding.status} />
            <span className="min-w-0 flex-1">
              <Prose text={finding.title} />
            </span>
            <Button
              onClick={() => {
                setTarget(null);
                navigate("diagnostics", finding.id);
              }}
            >
              View finding
            </Button>
          </div>
        ))}
        {tool.homepage && (
          <DocsLink url={tool.homepage}>{missing ? `Get ${tool.name}` : `${tool.name} website`}</DocsLink>
        )}
      </div>
    </details>
  );
}

export function Environment() {
  const { app, systemScan, runScan, setTarget, job } = useApp();
  const [query, setQuery] = useState("");
  const scan = () => {
    setTarget(null);
    void runScan(null);
  };
  const { system } = app;
  const about = `${system.os_name} ${system.os_version}, ${system.architecture}${system.shell ? `, ${system.shell}` : ""}`;
  if (!systemScan) {
    return (
      <PageLayout title="Environment" description={about}>
        <Panel>
          <Empty
            icon={Boxes}
            title="Your tools haven't been checked"
            action={
              <Button variant="primary" icon={Play} busy={job !== null} onClick={scan}>
                Scan this computer
              </Button>
            }
          >
            A scan finds 22 common languages and tools, and shows which copy of each one your terminal uses.
          </Empty>
        </Panel>
      </PageLayout>
    );
  }
  const words = query.trim().toLowerCase();
  const visible = systemScan.tools.filter((tool) => tool.name.toLowerCase().includes(words));
  const order: ToolState[] = ["installed", "broken", "not_on_path", "not_found"];
  return (
    <PageLayout
      title="Environment"
      description={
        <>
          {about}. Checked {relativeTime(systemScan.started_at).toLowerCase()}.
        </>
      }
      actions={<SearchInput label="Find a tool" value={query} onChange={setQuery} className="w-52" />}
    >
      <div className="space-y-8">
        {groups.map((group) => {
          const tools = visible
            .filter((tool) => tool.group === group.id)
            .sort((a, b) => order.indexOf(a.state) - order.indexOf(b.state));
          if (!tools.length) return null;
          return (
            <section key={group.id}>
              <SectionTitle>{group.title}</SectionTitle>
              <Panel className="overflow-hidden">
                {tools.map((tool) => (
                  <ToolRow
                    key={tool.id}
                    tool={tool}
                    problems={systemScan.findings.filter((finding) => concerns(finding, tool))}
                  />
                ))}
              </Panel>
            </section>
          );
        })}
        {!visible.length && <p className="text-muted">No supported tool is called “{query}”.</p>}
      </div>
    </PageLayout>
  );
}
