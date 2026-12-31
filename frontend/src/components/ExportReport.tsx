import { Copy, Download } from "lucide-react";
import { useId, useState } from "react";
import { Dialog } from "@/components/Dialog";
import { useToast } from "@/components/Toast";
import { Button, Notice, Segmented, Switch } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { api } from "@/services/api";
import type { ReportFormat, Scan } from "@/types";

const descriptions: Record<ReportFormat, string> = {
  html: "A styled page that opens in any browser. Best for sharing with people.",
  markdown: "Plain text with formatting. Best for issues, pull requests and chat.",
  json: "Structured data. Best for scripts.",
};

export function ExportReport({ scan, onClose }: { scan: Scan; onClose: () => void }) {
  const { app } = useApp();
  const toast = useToast();
  const [format, setFormat] = useState<ReportFormat>("html");
  const [redact, setRedact] = useState(app.settings.redact_reports);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const label = useId();
  const description = useId();

  const run = async (use: (report: { text: string; name: string }) => Promise<void> | void, message: string) => {
    setBusy(true);
    setError(null);
    try {
      await use(await api.report(scan.id, format, redact));
      toast({ tone: "ok", message });
      onClose();
    } catch (problem) {
      const denied = problem instanceof DOMException;
      setError(
        denied
          ? "Your browser didn't allow copying. Download the report instead."
          : problem instanceof Error
            ? problem.message
            : "The report couldn't be created.",
      );
      setBusy(false);
    }
  };
  const save = ({ text, name }: { text: string; name: string }) => {
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <Dialog
      title="Export report"
      onClose={onClose}
      footer={
        <>
          <Button icon={Copy} disabled={busy} onClick={() => run((r) => navigator.clipboard.writeText(r.text), "Report copied")}>
            Copy
          </Button>
          <Button variant="primary" icon={Download} busy={busy} onClick={() => run(save, "Report downloaded")}>
            Download
          </Button>
        </>
      }
    >
      <div className="mt-1">
        <Segmented
          label="Format"
          value={format}
          onChange={setFormat}
          options={[
            { value: "html", label: "HTML" },
            { value: "markdown", label: "Markdown" },
            { value: "json", label: "JSON" },
          ]}
        />
        <p className="mt-2 text-muted">{descriptions[format]}</p>
      </div>
      <div className="mt-5 flex items-start justify-between gap-6">
        <div>
          <p id={label} className="font-medium">
            Remove personal details
          </p>
          <p id={description} className="text-muted">
            Replaces your username, home folder and anything that looks like a password or key.
          </p>
        </div>
        <Switch checked={redact} onChange={setRedact} labelledBy={label} describedBy={description} />
      </div>
      {error && (
        <div className="mt-5">
          <Notice tone="bad">{error}</Notice>
        </div>
      )}
    </Dialog>
  );
}
