import { ArrowLeft, CircleCheck, FileOutput, History as HistoryIcon, Trash2, TriangleAlert, Undo2 } from "lucide-react";
import { useDeferredValue, useEffect, useState } from "react";
import { ConfirmDialog } from "@/components/Dialog";
import { ExportReport } from "@/components/ExportReport";
import { CountsLine } from "@/components/Status";
import { useToast } from "@/components/Toast";
import { Button, Empty, IconButton, Loading, Notice, Panel, Prose, SearchInput, Segmented, Select } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { useAsync } from "@/hooks/useAsync";
import { navigate } from "@/hooks/useRoute";
import { PageLayout } from "@/layouts/PageLayout";
import { FindingBrowser } from "@/pages/Diagnostics";
import { api, HISTORY_PAGE } from "@/services/api";
import { basename, clockTime, dayLabel } from "@/services/format";
import type { FindingRef, RepairOutcome, RepairRecord, ScanKind, ScanSummary } from "@/types";

function byDay<T>(items: T[], time: (item: T) => string): [string, T[]][] {
  const days = new Map<string, T[]>();
  for (const item of items) {
    const day = dayLabel(time(item));
    days.set(day, [...(days.get(day) ?? []), item]);
  }
  return [...days];
}

function Changes({ refs, resolved }: { refs: FindingRef[]; resolved: boolean }) {
  const Icon = resolved ? CircleCheck : TriangleAlert;
  return refs.slice(0, 3).map((ref) => (
    <span key={ref.id} className="flex items-start gap-1.5 text-muted">
      <Icon size={13} className={`mt-1 shrink-0 ${resolved ? "text-ok" : "text-warn"}`} aria-hidden />
      <span className="min-w-0">
        {resolved ? "Resolved: " : "New: "}
        <Prose text={ref.title} />
      </span>
    </span>
  ));
}

function Timeline({ scans }: { scans: ScanSummary[] }) {
  return (
    <div className="space-y-7">
      {byDay(scans, (scan) => scan.started_at).map(([day, items]) => (
        <section key={day}>
          <h2 className="mb-2 font-semibold">{day}</h2>
          <Panel className="divide-y divide-line overflow-hidden">
            {items.map((scan) => (
              <button
                key={scan.id}
                type="button"
                onClick={() => navigate("history", scan.id)}
                className="flex w-full items-start gap-4 px-4 py-3 text-left transition-colors duration-75 hover:bg-hover focus-visible:-outline-offset-2"
              >
                <time dateTime={scan.started_at} className="w-16 shrink-0 text-muted tabular-nums">
                  {clockTime(scan.started_at)}
                </time>
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-baseline justify-between gap-x-4">
                    <span className="truncate font-medium">{scan.kind === "system" ? "This computer" : scan.name}</span>
                    <CountsLine counts={scan.counts} />
                  </span>
                  <Changes refs={scan.resolved_findings} resolved />
                  <Changes refs={scan.new_findings} resolved={false} />
                </span>
              </button>
            ))}
          </Panel>
        </section>
      ))}
    </div>
  );
}

const outcomes: Record<RepairOutcome, { label: string; colour: string }> = {
  verified: { label: "Fixed and verified", colour: "text-ok" },
  not_verified: { label: "Not verified", colour: "text-warn" },
  failed: { label: "Failed", colour: "text-bad" },
  undone: { label: "Undone", colour: "text-muted" },
  dry_run: { label: "Preview only", colour: "text-muted" },
};

function Repairs() {
  const { data, error, reload } = useAsync("repairs", api.repairs);
  const { runScan } = useApp();
  const toast = useToast();
  const [undoing, setUndoing] = useState<RepairRecord | null>(null);
  const undo = async (record: RepairRecord) => {
    try {
      const result = await api.undoRepair(record.id);
      toast({ tone: "ok", message: result.message });
      await reload();
      void runScan(record.project_path);
    } catch (problem) {
      toast({ tone: "bad", message: problem instanceof Error ? problem.message : "It couldn't be undone." });
    }
  };
  if (error) return <Notice tone="bad">{error}</Notice>;
  if (!data) return <Loading label="Loading repairs" />;
  if (!data.length) {
    return (
      <Panel>
        <Empty icon={HistoryIcon} title="No repairs yet">
          Every change DevSetup Doctor makes is recorded here, including the ones that didn't work.
        </Empty>
      </Panel>
    );
  }
  return (
    <div className="space-y-7">
      {byDay(data, (record) => record.created_at).map(([day, records]) => (
        <section key={day}>
          <h2 className="mb-2 font-semibold">{day}</h2>
          <Panel className="divide-y divide-line">
            {records.map((record) => (
              <div key={record.id} className="flex items-start gap-4 px-4 py-3">
                <time dateTime={record.created_at} className="w-16 shrink-0 text-muted tabular-nums">
                  {clockTime(record.created_at)}
                </time>
                <div className="min-w-0 flex-1">
                  <p className="font-medium">
                    {record.title} in {basename(record.project_path)}
                  </p>
                  <p className="break-words text-muted">
                    <span className={`font-medium ${outcomes[record.outcome].colour}`}>
                      {outcomes[record.outcome].label}.
                    </span>{" "}
                    {record.message}
                  </p>
                </div>
                {record.can_undo && (
                  <Button icon={Undo2} onClick={() => setUndoing(record)}>
                    Undo
                  </Button>
                )}
              </div>
            ))}
          </Panel>
        </section>
      ))}
      {undoing && (
        <ConfirmDialog
          title="Undo this repair?"
          action="Undo"
          onClose={() => setUndoing(null)}
          onConfirm={() => void undo(undoing)}
        >
          The file goes back to how it was before “{undoing.title}”. If you've edited it since, nothing is changed.
        </ConfirmDialog>
      )}
    </div>
  );
}

function PastScan({ id }: { id: string }) {
  const { data: scan, error } = useAsync(id, () => api.scan(id));
  const toast = useToast();
  const [selected, setSelected] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const back = (
    <Button variant="quiet" icon={ArrowLeft} className="-ml-3" onClick={() => navigate("history")}>
      All scans
    </Button>
  );
  if (error || !scan) {
    return (
      <PageLayout title="Past scan">
        {back}
        {error ? <Notice tone="bad">{error}</Notice> : <Loading label="Loading the scan" />}
      </PageLayout>
    );
  }
  return (
    <PageLayout
      title={scan.project?.name ?? "This computer"}
      description={
        <span className="flex flex-wrap items-center gap-x-3">
          {dayLabel(scan.started_at)} at {clockTime(scan.started_at)}
          <CountsLine counts={scan.counts} />
        </span>
      }
      actions={
        <>
          <Button icon={FileOutput} onClick={() => setExporting(true)}>
            Export report
          </Button>
          <IconButton icon={Trash2} label="Delete this scan" className="size-8" onClick={() => setDeleting(true)} />
        </>
      }
    >
      <div className="mb-3">{back}</div>
      <FindingBrowser scan={scan} selectedId={selected} onSelect={setSelected} withRepairs={false} />
      {exporting && <ExportReport scan={scan} onClose={() => setExporting(false)} />}
      {deleting && (
        <ConfirmDialog
          danger
          title="Delete this scan?"
          action="Delete"
          onClose={() => setDeleting(false)}
          onConfirm={() =>
            api.deleteScan(scan.id).then(
              () => navigate("history"),
              (problem: Error) => toast({ tone: "bad", message: problem.message }),
            )
          }
        >
          It's removed from your history for good.
        </ConfirmDialog>
      )}
    </PageLayout>
  );
}

function Scans() {
  const { app, job } = useApp();
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState<ScanKind | "">("");
  const [problems, setProblems] = useState<"" | "problems">("");
  const [older, setOlder] = useState<ScanSummary[]>([]);
  const [more, setMore] = useState(true);
  const search = useDeferredValue(query);
  const filter = { query: search, kind, problemsOnly: problems !== "" };
  // Reloads when a scan finishes, as well as when the filters change.
  const key = JSON.stringify([filter, job === null]);
  const { data, error, loading } = useAsync(key, () => api.history(filter));
  useEffect(() => {
    setOlder([]);
    setMore(true);
  }, [key]);

  const scans = [...(data ?? []), ...older];
  const filtered = Boolean(search || kind || problems);
  const loadMore = async () => {
    const next = await api.history({ ...filter, offset: scans.length }).catch(() => []);
    setOlder((all) => [...all, ...next]);
    setMore(next.length === HISTORY_PAGE);
  };
  return (
    <>
      <div className="mb-5 flex flex-wrap gap-2">
        <SearchInput label="Search projects and findings" value={query} onChange={setQuery} className="min-w-52 flex-1" />
        <Select
          label="Kind of scan"
          value={kind}
          onChange={setKind}
          className="w-36"
          options={[
            { value: "", label: "Every scan" },
            { value: "project", label: "Projects" },
            { value: "system", label: "This computer" },
          ]}
        />
        <Select
          label="Results"
          value={problems}
          onChange={setProblems}
          className="w-36"
          options={[
            { value: "", label: "Any result" },
            { value: "problems", label: "With problems" },
          ]}
        />
      </div>
      {!app.settings.history_enabled && (
        <div className="mb-5">
          <Notice tone="warn">New scans aren't being saved. You can turn this back on in Settings.</Notice>
        </div>
      )}
      {error && <Notice tone="bad">{error}</Notice>}
      {!data && loading && <Loading label="Loading scans" />}
      {data && !scans.length && (
        <Panel>
          <Empty icon={HistoryIcon} title={filtered ? "Nothing matches" : "No scans yet"}>
            {filtered
              ? "Try different words, or a wider filter."
              : "Each scan is kept here so you can see what changed and what was resolved."}
          </Empty>
        </Panel>
      )}
      <Timeline scans={scans} />
      {more && data?.length === HISTORY_PAGE && (
        <div className="mt-6 text-center">
          <Button onClick={loadMore}>Show older scans</Button>
        </div>
      )}
    </>
  );
}

export function History({ item }: { item: string | null }) {
  const [view, setView] = useState<"scans" | "repairs">("scans");
  if (item) return <PastScan key={item} id={item} />;
  return (
    <PageLayout
      title="History"
      actions={
        <Segmented
          label="Show"
          value={view}
          onChange={setView}
          options={[
            { value: "scans", label: "Scans" },
            { value: "repairs", label: "Repairs" },
          ]}
        />
      }
    >
      {view === "scans" ? <Scans /> : <Repairs />}
    </PageLayout>
  );
}
