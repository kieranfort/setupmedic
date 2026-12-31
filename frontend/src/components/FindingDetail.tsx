import { Wrench } from "lucide-react";
import { StatusText } from "@/components/Status";
import { Button, CopyButton, DocsLink, Facts, Prose } from "@/components/ui";
import { confidenceLabels, isProblem, severityLabels } from "@/services/format";
import type { Finding, RepairPlan } from "@/types";

function asText(finding: Finding): string {
  const evidence = finding.evidence.map((e) => `- ${e.label}: ${e.value}`).join("\n");
  return [finding.title, finding.description, evidence, finding.explanation, finding.recommendation]
    .filter(Boolean)
    .join("\n\n")
    .replaceAll("`", "");
}

/** "High severity", and how sure the check is when it isn't certain. */
export function Seriousness({ finding }: { finding: Finding }) {
  if (!isProblem(finding)) return null;
  return (
    <span className="text-muted">
      {severityLabels[finding.severity]} severity
      {finding.confidence !== "confirmed" && `, ${confidenceLabels[finding.confidence].toLowerCase()}`}
    </span>
  );
}

export function FindingBody({
  finding,
  plan,
  onShowPlan,
}: {
  finding: Finding;
  plan?: RepairPlan;
  onShowPlan?: (plan: RepairPlan) => void;
}) {
  return (
    <div className="space-y-5">
      <p>
        <Prose text={finding.description} />
      </p>
      {finding.evidence.length > 0 && (
        <section>
          <h3 className="mb-1.5 font-semibold">Evidence</h3>
          <Facts
            items={finding.evidence.map((item) => ({
              label: item.label,
              value: <span className="font-mono text-xs">{item.value}</span>,
            }))}
          />
        </section>
      )}
      {finding.explanation && (
        <section>
          <h3 className="mb-1 font-semibold">Why this matters</h3>
          <p className="max-w-prose text-muted">
            <Prose text={finding.explanation} />
          </p>
        </section>
      )}
      {finding.recommendation && (
        <section>
          <h3 className="mb-1 font-semibold">What to do</h3>
          <p className="max-w-prose">
            <Prose text={finding.recommendation} />
          </p>
        </section>
      )}
      {(plan || finding.docs_url) && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          {plan && onShowPlan && (
            <Button icon={Wrench} variant={plan.automatic ? "primary" : "secondary"} onClick={() => onShowPlan(plan)}>
              {plan.automatic ? "Review the repair" : "Show the steps"}
            </Button>
          )}
          {finding.docs_url && <DocsLink url={finding.docs_url} />}
        </div>
      )}
    </div>
  );
}

export function FindingDetail(props: Parameters<typeof FindingBody>[0]) {
  const { finding } = props;
  return (
    <article>
      <header className="mb-4 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="flex flex-wrap gap-x-2">
            <StatusText status={finding.status} />
            <Seriousness finding={finding} />
          </p>
          <h2 className="mt-0.5 text-lg font-semibold">
            <Prose text={finding.title} />
          </h2>
        </div>
        <CopyButton text={asText(finding)} label="Copy this finding" />
      </header>
      <FindingBody {...props} />
    </article>
  );
}
