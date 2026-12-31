import type { Job } from "@/types";

export function ProgressBar({ job }: { job: Job }) {
  const share = job.total ? job.completed / job.total : 0;
  return (
    <div
      role="progressbar"
      aria-label="Scan progress"
      aria-valuemin={0}
      aria-valuemax={job.total}
      aria-valuenow={job.completed}
      className="h-1 overflow-hidden rounded-full bg-selected"
    >
      <div
        className="h-full origin-left rounded-full bg-accent transition-transform duration-200 ease-out"
        style={{ transform: `scaleX(${Math.max(0.04, share)})` }}
      />
    </div>
  );
}
