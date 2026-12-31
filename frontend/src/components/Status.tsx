import { CircleCheck, CircleDashed, CircleMinus, CircleX, type LucideIcon, TriangleAlert } from "lucide-react";
import { cx } from "@/components/ui";
import { plural, statusLabels } from "@/services/format";
import type { Counts, Status } from "@/types";

const looks: Record<Status, { icon: LucideIcon; colour: string }> = {
  failed: { icon: CircleX, colour: "text-bad" },
  warning: { icon: TriangleAlert, colour: "text-warn" },
  passed: { icon: CircleCheck, colour: "text-ok" },
  skipped: { icon: CircleMinus, colour: "text-muted" },
  not_applicable: { icon: CircleDashed, colour: "text-muted" },
};

export function StatusIcon({ status, size = 16 }: { status: Status; size?: number }) {
  const { icon: Icon, colour } = looks[status];
  return <Icon size={size} className={cx("shrink-0", colour)} role="img" aria-label={statusLabels[status]} />;
}

export function StatusText({ status, children }: { status: Status; children?: string }) {
  return <span className={cx("font-medium", looks[status].colour)}>{children ?? statusLabels[status]}</span>;
}

/** Real totals, in a line of text. There is deliberately no overall score. */
export function CountsLine({ counts }: { counts: Counts }) {
  const parts: [Status, string][] = [];
  if (counts.failed) parts.push(["failed", `${counts.failed} failed`]);
  if (counts.warning) parts.push(["warning", plural(counts.warning, "warning")]);
  parts.push(["passed", `${counts.passed} passed`]);
  return (
    <span className="inline-flex flex-wrap gap-x-3 tabular-nums">
      {parts.map(([status, text]) => (
        <span key={status} className={cx("inline-flex items-center gap-1", looks[status].colour)}>
          {(({ icon: Icon }) => <Icon size={13} aria-hidden />)(looks[status])}
          {text}
        </span>
      ))}
    </span>
  );
}
