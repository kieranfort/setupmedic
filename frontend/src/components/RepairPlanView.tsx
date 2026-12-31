import { CircleCheck, CircleX, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { Dialog } from "@/components/Dialog";
import { StatusIcon } from "@/components/Status";
import { Button, Command, Diff, Facts, Notice, Prose } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { api, ApiError } from "@/services/api";
import { insideProject, projectName } from "@/services/format";
import type { RepairPlan, RepairRecord, RepairStep, Status } from "@/types";

export function Steps({ steps }: { steps: RepairStep[] }) {
  return (
    <ol className="space-y-4">
      {steps.map((step, index) => (
        <li key={index} className="grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-2">
          <span className="text-muted tabular-nums">{index + 1}</span>
          <div>
            <p className="font-medium">
              <Prose text={step.title} />
            </p>
            {step.detail && (
              <p className="mt-0.5 break-words text-muted">
                <Prose text={step.detail} />
              </p>
            )}
            {step.command && (
              <div className="mt-2">
                <Command>{step.command}</Command>
              </div>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}

const quoted = (command: string[]) => command.map((part) => (/[\s"']/.test(part) ? `"${part}"` : part)).join(" ");

export function Preview({ plan }: { plan: RepairPlan }) {
  return (
    <div className="space-y-3">
      {plan.actions.map((action, index) => (
        <div key={index}>
          <p className="mb-1.5 text-muted">{action.summary}</p>
          {action.command && <Command>{quoted(action.command)}</Command>}
          {action.diff && <Diff text={action.diff} />}
        </div>
      ))}
    </div>
  );
}

const outcomes = {
  verified: { icon: CircleCheck, colour: "text-ok", title: "Fixed and verified" },
  not_verified: { icon: TriangleAlert, colour: "text-warn", title: "Changed, but not verified" },
  failed: { icon: CircleX, colour: "text-bad", title: "The repair didn't work" },
  undone: { icon: CircleCheck, colour: "text-muted", title: "Undone" },
  dry_run: { icon: CircleCheck, colour: "text-muted", title: "Preview only" },
};

const verificationStatus: Record<string, Status> = {
  Passed: "passed",
  "Still a warning": "warning",
  "Still failing": "failed",
};

export function RepairOutcomeView({ record }: { record: RepairRecord }) {
  const { icon: Icon, colour, title } = outcomes[record.outcome];
  return (
    <div className="space-y-4">
      <div className="flex items-start gap-3">
        <Icon size={20} className={`mt-0.5 shrink-0 ${colour}`} aria-hidden />
        <div>
          <p className="font-semibold">{title}</p>
          <p className="text-muted">{record.message}</p>
        </div>
      </div>
      {record.verification.length > 0 && (
        <ul className="space-y-1.5 border-t border-line pt-4">
          {record.verification.map((item) => (
            <li key={item.label} className="flex items-center gap-2">
              <StatusIcon status={verificationStatus[item.value] ?? "skipped"} />
              <span className="min-w-0 flex-1">
                <Prose text={item.label} />
              </span>
              <span className="text-muted">{item.value}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Affected({ plan, projectPath }: { plan: RepairPlan; projectPath: string | null }) {
  if (!plan.affected.length) return "Nothing in the project";
  return (
    <span className="flex flex-wrap gap-x-3">
      {plan.affected.map((path) => (
        <span key={path} title={path} className="font-mono text-xs leading-[1.75]">
          {insideProject(path, projectPath)}
        </span>
      ))}
    </span>
  );
}

export function PlanView({ plan, projectPath }: { plan: RepairPlan; projectPath: string | null }) {
  const { app, job } = useApp();
  const [approving, setApproving] = useState(false);
  return (
    <article className="space-y-5">
      <header>
        <p className="font-medium text-muted">{plan.automatic ? "Can be done for you" : "Steps for you to follow"}</p>
        <h2 className="mt-0.5 text-lg font-semibold">
          <Prose text={plan.title} />
        </h2>
        <p className="mt-2.5 max-w-prose">
          <Prose text={plan.explanation} />
        </p>
      </header>
      {plan.automatic ? (
        <section>
          <h3 className="mb-1.5 font-semibold">Exactly what will happen</h3>
          <Preview plan={plan} />
        </section>
      ) : (
        <Steps steps={plan.steps} />
      )}
      <Facts
        items={[
          { label: "Fixes", value: <Prose text={plan.problem} /> },
          { label: "Changes", value: <Affected plan={plan} projectPath={projectPath} /> },
          { label: "Effect", value: plan.consequences },
          { label: "To undo", value: <Prose text={plan.reversibility} /> },
          { label: "How it's checked", value: <Prose text={plan.verification} /> },
        ]}
      />
      {plan.automatic && projectPath && (
        <div className="space-y-2">
          <Button variant="primary" disabled={!app.can_repair || job !== null} onClick={() => setApproving(true)}>
            Make this change…
          </Button>
          {!app.can_repair && (
            <p className="text-muted">Repairs are turned off because SetupMedic is running as an administrator.</p>
          )}
        </div>
      )}
      {approving && projectPath && (
        <ApproveDialog plan={plan} projectPath={projectPath} onClose={() => setApproving(false)} />
      )}
    </article>
  );
}

export function ApproveDialog({
  plan,
  projectPath,
  onClose,
}: {
  plan: RepairPlan;
  projectPath: string;
  onClose: () => void;
}) {
  const { app, acceptScan, runScan } = useApp();
  const [state, setState] = useState<"review" | "working" | "done" | "refused">("review");
  const [refusal, setRefusal] = useState({ title: "", message: "" });
  const [result, setResult] = useState<Awaited<ReturnType<typeof api.applyRepair>> | null>(null);

  const close = () => {
    // Shown only now, because the new scan removes this plan from the page.
    if (result?.scan) acceptScan(result.scan);
    onClose();
  };
  const apply = async () => {
    setState("working");
    try {
      setResult(await api.applyRepair(projectPath, plan));
      setState("done");
    } catch (error) {
      // Only the app's own refusal proves nothing happened. A lost connection doesn't.
      const refused = error instanceof ApiError && error.status >= 400 && error.status < 500;
      setRefusal({
        title: refused ? "Nothing was changed" : "The result isn't known",
        message: `${error instanceof Error ? error.message : "Something went wrong."}${
          refused ? "" : " The repair may have been made. Diagnose the project again to find out."
        }`,
      });
      setState("refused");
    }
  };

  if (state === "refused") {
    const again = () => {
      onClose();
      void runScan(projectPath);
    };
    return (
      <Dialog
        title={refusal.title}
        onClose={again}
        footer={
          <Button variant="primary" onClick={again}>
            Diagnose again
          </Button>
        }
      >
        <Notice tone="warn">{refusal.message}</Notice>
      </Dialog>
    );
  }

  if (state === "done" && result) {
    return (
      <Dialog
        title={plan.title}
        onClose={close}
        footer={
          <Button variant="primary" onClick={close}>
            Done
          </Button>
        }
      >
        <RepairOutcomeView record={result.record} />
      </Dialog>
    );
  }
  return (
    <Dialog
      wide
      title={`${plan.title}?`}
      onClose={onClose}
      busy={state === "working"}
      footer={
        <>
          <Button onClick={onClose} disabled={state === "working"}>
            Cancel
          </Button>
          <Button variant="primary" busy={state === "working"} onClick={apply}>
            {state === "working" ? "Making the change and checking it" : "Approve"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Preview plan={plan} />
        <Facts
          items={[
            { label: "Project", value: projectName(projectPath, app.projects) },
            { label: "Changes", value: <Affected plan={plan} projectPath={projectPath} /> },
            { label: "Effect", value: plan.consequences },
            { label: "To undo", value: <Prose text={plan.reversibility} /> },
          ]}
        />
      </div>
    </Dialog>
  );
}
