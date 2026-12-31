import { FolderOpen } from "lucide-react";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { ProgressBar, progressText } from "@/components/ScanProgress";
import { StatusIcon } from "@/components/Status";
import { Button, Prose } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { navigate } from "@/hooks/useRoute";
import { isProblem, plural, problemCount } from "@/services/format";
import type { Scan } from "@/types";

const promises = [
  ["It only looks", "Scans read configuration files and ask tools for their versions. Your code is never run."],
  ["It stays here", "There's no account and no tracking. Nothing is uploaded, and .env files are never opened."],
  ["You decide", "Every repair shows exactly what will change, and waits for your approval."],
];

export function Onboarding({ onAddProject }: { onAddProject: () => void }) {
  const { app, job, runScan, updateSettings } = useApp();
  const [scan, setScan] = useState<Scan | null>(null);
  const finish = () => updateSettings({ onboarding_complete: true });
  const computer = `${app.system.os_name} ${app.system.os_version}`;

  let content = (
    <>
      <h1 className="text-2xl font-semibold">Find out why your code won't run</h1>
      <p className="mt-3 text-lg text-muted">
        SetupMedic checks your developer tools and projects, explains what's wrong, and helps you fix it.
      </p>
      <dl className="mt-8 space-y-4">
        {promises.map(([title, detail]) => (
          <div key={title}>
            <dt className="font-semibold">{title}</dt>
            <dd className="text-muted">{detail}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-9 flex flex-wrap gap-2">
        <Button variant="primary" onClick={async () => setScan(await runScan(null))}>
          Check this {app.system.os === "macos" ? "Mac" : "computer"}
        </Button>
        <Button variant="quiet" onClick={finish}>
          Skip
        </Button>
      </div>
      <p className="mt-4 text-muted">You're using {computer}, which is {app.system.os === "other" ? "not fully " : ""}supported.</p>
    </>
  );

  if (job) {
    content = (
      <div role="status">
        <h1 className="text-2xl font-semibold">Checking {computer}</h1>
        <p className="mt-3 mb-5 text-muted">{progressText(job)}</p>
        <ProgressBar job={job} />
      </div>
    );
  } else if (scan) {
    const found = scan.tools.filter((tool) => tool.state !== "not_found");
    const problems = scan.findings.filter(isProblem);
    content = (
      <>
        <h1 className="text-2xl font-semibold">
          {problems.length ? `Found ${plural(problemCount(scan), "thing")} to look at` : "No problems found"}
        </h1>
        <p className="mt-3 text-muted">
          {plural(found.length, "tool")} found, and {plural(scan.counts.passed, "check")} passed.
        </p>
        {problems.length > 0 && (
          <ul className="mt-6 space-y-2.5">
            {problems.slice(0, 4).map((finding) => (
              <li key={finding.id} className="flex items-start gap-2.5">
                <span className="mt-0.5">
                  <StatusIcon status={finding.status} />
                </span>
                <span>
                  <Prose text={finding.title} />
                </span>
              </li>
            ))}
            {problems.length > 4 && <li className="pl-6.5 text-muted">And {problems.length - 4} more</li>}
          </ul>
        )}
        <div className="mt-9 flex flex-wrap gap-2">
          <Button
            variant="primary"
            icon={FolderOpen}
            onClick={() => {
              void finish();
              onAddProject();
            }}
          >
            Choose a project
          </Button>
          <Button
            onClick={() => {
              void finish();
              navigate("overview");
            }}
          >
            See the results
          </Button>
        </div>
      </>
    );
  }
  return (
    <main className="flex min-h-dvh items-center justify-center px-6 py-12">
      <div className="w-full max-w-md">
        <div className="mb-7">
          <Logo size={44} />
        </div>
        <div key={job ? "scanning" : scan ? "results" : "welcome"} className="animate-appear">
          {content}
        </div>
      </div>
    </main>
  );
}
