import { ChevronRight } from "lucide-react";
import { type ReactNode, useId, useState } from "react";
import { ConfirmDialog } from "@/components/Dialog";
import { useToast } from "@/components/Toast";
import { Button, Facts, Panel, Segmented, Select, Switch } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { useAsync } from "@/hooks/useAsync";
import { PageLayout } from "@/layouts/PageLayout";
import { api } from "@/services/api";
import type { CheckInfo } from "@/types";

function Row({
  title,
  description,
  control,
}: {
  title: string;
  description?: ReactNode;
  control: (ids: { labelledBy: string; describedBy: string }) => ReactNode;
}) {
  const labelledBy = useId();
  const describedBy = useId();
  return (
    <div className="flex items-center justify-between gap-x-6 gap-y-2.5 px-4 py-3">
      <div className="min-w-0">
        <p id={labelledBy} className="font-medium">
          {title}
        </p>
        {description && (
          <p id={describedBy} className="max-w-prose text-muted">
            {description}
          </p>
        )}
      </div>
      <div className="shrink-0">{control({ labelledBy, describedBy })}</div>
    </div>
  );
}

/** Names sit beside their settings when there's room. */
const section = "grid gap-x-10 gap-y-2.5 lg:grid-cols-[10rem_minmax(0,1fr)]";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className={section}>
      <h2 className="text-lg font-semibold lg:pt-2.5">{title}</h2>
      <Panel className="min-w-0 divide-y divide-line">{children}</Panel>
    </section>
  );
}

function Checks({ checks }: { checks: CheckInfo[] }) {
  const { app, updateSettings } = useApp();
  const disabled = new Set(app.settings.disabled_checks);
  const toggle = (id: string, on: boolean) => {
    const next = new Set(disabled);
    if (on) next.delete(id);
    else next.add(id);
    void updateSettings({ disabled_checks: [...next] });
  };
  return (
    <div className="grid gap-x-8 gap-y-5 px-4 pt-1 pb-4 sm:grid-cols-2">
      {(["system", "project"] as const).map((scope) => (
        <fieldset key={scope}>
          <legend className="mb-1.5 text-muted">{scope === "system" ? "This computer" : "Projects"}</legend>
          {checks
            .filter((check) => check.scope === scope)
            .map((check) => (
              <label key={check.id} className="flex items-start gap-2.5 py-1">
                <input
                  type="checkbox"
                  className="mt-1 size-3.5 shrink-0 accent-accent-fill"
                  checked={!disabled.has(check.id)}
                  onChange={(event) => toggle(check.id, event.target.checked)}
                />
                <span>
                  {check.title}
                  {check.network && <span className="text-muted"> (uses the network)</span>}
                </span>
              </label>
            ))}
        </fieldset>
      ))}
    </div>
  );
}

export function SettingsPage() {
  const { app, updateSettings, forgetScans } = useApp();
  const { settings } = app;
  const toast = useToast();
  const { data: checks } = useAsync("checks", api.checks);
  const [clearing, setClearing] = useState(false);
  const off = settings.disabled_checks.length;
  return (
    <PageLayout title="Settings" description="Changes are saved as you make them.">
      <div className="space-y-9">
        <Section title="Appearance">
          <Row
            title="Theme"
            control={() => (
              <Segmented
                label="Theme"
                value={settings.theme}
                onChange={(theme) => updateSettings({ theme })}
                options={[
                  { value: "system", label: "Match system" },
                  { value: "light", label: "Light" },
                  { value: "dark", label: "Dark" },
                ]}
              />
            )}
          />
        </Section>

        <Section title="Keyboard">
          <Row
            title="Single-key shortcuts"
            description="Such as R to scan and / to search. Press ? to see them all."
            control={(ids) => (
              <Switch
                {...ids}
                checked={settings.single_key_shortcuts}
                onChange={(single_key_shortcuts) => updateSettings({ single_key_shortcuts })}
              />
            )}
          />
        </Section>

        <Section title="Scanning">
          <Row
            title="Scan this computer when SetupMedic opens"
            control={(ids) => (
              <Switch
                {...ids}
                checked={settings.scan_on_launch}
                onChange={(scan_on_launch) => updateSettings({ scan_on_launch })}
              />
            )}
          />
          <Row
            title="Show a filter for passed checks"
            description="They're always counted, and always included in reports."
            control={(ids) => (
              <Switch
                {...ids}
                checked={settings.show_passed}
                onChange={(show_passed) => updateSettings({ show_passed })}
              />
            )}
          />
          <Row
            title="Wait for each tool"
            description="A tool that takes longer than this to answer is reported as not working."
            control={() => (
              <Select
                label="Wait for each tool"
                className="w-32"
                value={settings.command_timeout}
                onChange={(command_timeout) => updateSettings({ command_timeout })}
                options={[...new Set([4, 8, 15, 30, settings.command_timeout])]
                  .sort((a, b) => a - b)
                  .map((value) => ({ value, label: `${value} seconds` }))}
              />
            )}
          />
          <details className="group">
            <summary className="flex list-none items-center justify-between gap-6 px-4 py-3 transition-colors hover:bg-hover focus-visible:-outline-offset-2">
              <span>
                <span className="block font-medium">Choose which checks run</span>
                <span className="text-muted">
                  {off ? `${off} turned off` : "Every check is on"}
                  {checks ? `, ${checks.length} available` : ""}
                </span>
              </span>
              <ChevronRight
                size={16}
                className="shrink-0 text-muted transition-transform group-open:rotate-90"
                aria-hidden
              />
            </summary>
            {checks && <Checks checks={checks} />}
          </details>
        </Section>

        <Section title="Privacy">
          <Row
            title="Look for known vulnerabilities online"
            description="Uses pip-audit and OSV-Scanner if you've installed them. They send the names and versions of a project's packages to public databases. Your code and settings are never sent."
            control={(ids) => (
              <Switch
                {...ids}
                checked={settings.network_checks}
                onChange={(network_checks) => updateSettings({ network_checks })}
              />
            )}
          />
          <Row
            title="Remove personal details from reports"
            description="You can change this for each report when you export it."
            control={(ids) => (
              <Switch
                {...ids}
                checked={settings.redact_reports}
                onChange={(redact_reports) => updateSettings({ redact_reports })}
              />
            )}
          />
        </Section>

        <Section title="History">
          <Row
            title="Save scans"
            description="Needed to show what changed and what was resolved. Repairs are always recorded."
            control={(ids) => (
              <Switch
                {...ids}
                checked={settings.history_enabled}
                onChange={(history_enabled) => updateSettings({ history_enabled })}
              />
            )}
          />
          <Row
            title="Keep history for"
            description="Older scans, repair records and file backups are deleted."
            control={() => (
              <Select
                label="Keep history for"
                className="w-32"
                value={settings.history_retention_days}
                onChange={(history_retention_days) => updateSettings({ history_retention_days })}
                options={[
                  { value: 7, label: "7 days" },
                  { value: 30, label: "30 days" },
                  { value: 90, label: "90 days" },
                  { value: 365, label: "1 year" },
                  { value: 0, label: "Forever" },
                ]}
              />
            )}
          />
          <Row
            title="Clear history"
            description="Deletes every scan, repair record and file backup."
            control={() => (
              <Button variant="danger" onClick={() => setClearing(true)}>
                Clear history…
              </Button>
            )}
          />
        </Section>

        <section className={section}>
          <h2 className="text-lg font-semibold">About</h2>
          <div className="lg:pt-0.5">
          <Facts
            items={[
              { label: "Version", value: app.version },
              { label: "Your data", value: <span className="font-mono text-xs">{app.data_dir}</span> },
              { label: "Accounts and tracking", value: "None. Everything stays on this computer." },
            ]}
          />
          <Button className="mt-4" onClick={() => updateSettings({ onboarding_complete: false })}>
            Show the introduction again
          </Button>
          </div>
        </section>
      </div>
      {clearing && (
        <ConfirmDialog
          danger
          title="Clear all history?"
          action="Clear history"
          onClose={() => setClearing(false)}
          onConfirm={() =>
            api.clearHistory().then(
              ({ message }) => {
                forgetScans();
                toast({ tone: "ok", message });
              },
              (error: Error) => toast({ tone: "bad", message: error.message }),
            )
          }
        >
          This deletes every scan, repair record and file backup, so earlier repairs can no longer be undone. Your
          projects aren't touched.
        </ConfirmDialog>
      )}
    </PageLayout>
  );
}
