import { FileOutput, ListChecks, Play, SearchX } from "lucide-react";
import { useMemo, useState } from "react";
import { ExportReport } from "@/components/ExportReport";
import { FindingDetail } from "@/components/FindingDetail";
import { MasterDetail } from "@/components/MasterDetail";
import { CountsLine, StatusIcon } from "@/components/Status";
import { Button, Empty, Loading, Panel, Prose, SearchInput, Segmented, Select } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { useRepairs } from "@/hooks/useRepairs";
import { navigate } from "@/hooks/useRoute";
import { PageLayout } from "@/layouts/PageLayout";
import { isProblem, relativeTime, severityLabels } from "@/services/format";
import type { Category, Finding, Scan, Severity } from "@/types";

const categoryLabels: Record<Category, string> = {
  system: "System",
  path: "PATH",
  python: "Python",
  node: "Node.js",
  git: "Git",
  tools: "Tools",
  project: "Project",
  security: "Security",
};

type Show = "problems" | "passed" | "skipped" | "all";

const matchesShow = (finding: Finding, show: Show) => {
  if (show === "problems") return isProblem(finding);
  if (show === "skipped") return finding.status === "skipped" || finding.status === "not_applicable";
  return show === "all" || finding.status === show;
};

/** Used for the current scan and for ones opened from History. */
export function FindingBrowser({
  scan,
  selectedId,
  onSelect,
  withRepairs = true,
}: {
  scan: Scan;
  selectedId: string | null;
  onSelect: (id: string | null, replace?: boolean) => void;
  withRepairs?: boolean;
}) {
  const { app } = useApp();
  const linked = scan.findings.find((finding) => finding.id === selectedId);
  const [show, setShow] = useState<Show>(linked && !isProblem(linked) ? "all" : "problems");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<Category | "">("");
  const [severity, setSeverity] = useState<Severity | "">("");
  const { planFor } = useRepairs(withRepairs ? scan : null);

  const categories = useMemo(() => [...new Set(scan.findings.map((f) => f.category))].sort(), [scan]);
  const words = query.trim().toLowerCase();
  const visible = scan.findings.filter(
    (finding) =>
      matchesShow(finding, show) &&
      (!category || finding.category === category) &&
      (!severity || finding.severity === severity) &&
      `${finding.title} ${finding.description} ${finding.evidence.map((e) => `${e.label} ${e.value}`).join(" ")}`
        .toLowerCase()
        .includes(words),
  );
  const chosen = visible.find((finding) => finding.id === selectedId);
  const selected = chosen ?? visible[0];
  const filtered = Boolean(words || category || severity);
  const shows: { value: Show; label: string }[] = [
    { value: "problems", label: "Problems" },
    ...(app.settings.show_passed ? [{ value: "passed" as const, label: "Passed" }] : []),
    { value: "skipped", label: "Skipped" },
    { value: "all", label: "All" },
  ];

  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <Segmented label="Show" value={show} onChange={setShow} options={shows} />
        <Select
          label="Category"
          value={category}
          onChange={setCategory}
          className="w-36"
          options={[
            { value: "", label: "Every category" },
            ...categories.map((value) => ({ value, label: categoryLabels[value] })),
          ]}
        />
        <Select
          label="Severity"
          value={severity}
          onChange={setSeverity}
          className="w-36"
          options={[
            { value: "", label: "Every severity" },
            ...(Object.keys(severityLabels) as Severity[]).map((value) => ({ value, label: severityLabels[value] })),
          ]}
        />
        <SearchInput label="Search findings" value={query} onChange={setQuery} className="min-w-48 flex-1" />
      </div>
      <MasterDetail
        label="Findings"
        items={visible}
        selected={selected}
        explicit={chosen !== undefined}
        getId={(finding) => finding.id}
        onSelect={(finding, replace) => onSelect(finding?.id ?? null, replace)}
        renderItem={(finding) => (
          <>
            <span className="mt-0.5">
              <StatusIcon status={finding.status} />
            </span>
            <span className="min-w-0">
              <span className="block">
                <Prose text={finding.title} />
              </span>
              <span className="block text-xs text-muted">{categoryLabels[finding.category]}</span>
            </span>
          </>
        )}
        empty={
          filtered ? (
            <Empty
              icon={SearchX}
              title="Nothing matches"
              action={
                <Button
                  onClick={() => {
                    setQuery("");
                    setCategory("");
                    setSeverity("");
                  }}
                >
                  Clear filters
                </Button>
              }
            >
              Try different words, or clear the filters.
            </Empty>
          ) : (
            <Empty icon={ListChecks} title={show === "problems" ? "No problems found" : "Nothing here"}>
              {show === "problems"
                ? "None of the checks that ran found anything wrong."
                : "No checks in this scan had that result."}
            </Empty>
          )
        }
      >
        {selected && (
          <FindingDetail
            key={selected.id}
            finding={selected}
            plan={planFor(selected)}
            onShowPlan={(plan) => navigate("fixes", plan.id)}
          />
        )}
      </MasterDetail>
    </>
  );
}

export function Diagnostics({ item }: { item: string | null }) {
  const { app, scan, target, runScan, job } = useApp();
  const [exporting, setExporting] = useState(false);
  const name = target ? (app.projects.find((p) => p.path === target)?.name ?? "This project") : "This computer";
  return (
    <PageLayout
      title="Diagnostics"
      description={
        scan && (
          <span className="flex flex-wrap items-center gap-x-3">
            <span>
              {name}, {relativeTime(scan.started_at).toLowerCase()}
            </span>
            <CountsLine counts={scan.counts} />
          </span>
        )
      }
      actions={
        scan && (
          <Button icon={FileOutput} onClick={() => setExporting(true)}>
            Export report
          </Button>
        )
      }
    >
      {scan === undefined && <Loading label="Loading findings" />}
      {scan === null && (
        <Panel>
          <Empty
            icon={ListChecks}
            title={`${name} hasn't been scanned`}
            action={
              <Button variant="primary" icon={Play} busy={job !== null} onClick={() => runScan()}>
                {target ? "Diagnose project" : "Scan this computer"}
              </Button>
            }
          >
            Findings appear here with the evidence behind each one.
          </Empty>
        </Panel>
      )}
      {scan && (
        <FindingBrowser
          key={scan.id}
          scan={scan}
          selectedId={item}
          onSelect={(id, replace) => navigate("diagnostics", id, replace)}
        />
      )}
      {exporting && scan && <ExportReport scan={scan} onClose={() => setExporting(false)} />}
    </PageLayout>
  );
}
