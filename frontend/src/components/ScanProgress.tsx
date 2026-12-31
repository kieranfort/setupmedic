import type { Job } from "@/types";

/** Messages are check names, which read like results without the count. */
export function progressText(job: Job) {
  // The first step reads the project or looks for tools, and the last one tidies up.
  if (job.completed === 0 || job.completed >= job.total) return job.message;
  return `Check ${job.completed} of ${job.total - 1}: ${job.message}`;
}

export function ProgressBar({ job, edge = false }: { job: Job; edge?: boolean }) {
  const share = job.total ? job.completed / job.total : 0;
  return (
    <div
      role="progressbar"
      aria-label="Scan progress"
      aria-valuemin={0}
      aria-valuemax={job.total}
      aria-valuenow={job.completed}
      className={edge ? "h-0.5 overflow-hidden" : "h-1 overflow-hidden rounded-full bg-selected"}
    >
      <div
        className="h-full origin-left rounded-full bg-accent transition-transform duration-200 ease-out"
        style={{ transform: `scaleX(${Math.max(0.04, share)})` }}
      />
    </div>
  );
}
