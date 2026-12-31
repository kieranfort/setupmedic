import { useAsync } from "@/hooks/useAsync";
import { api } from "@/services/api";
import type { Finding, Scan } from "@/types";

/** Repair plans for a scan. Plans from another scan are never returned. */
export function useRepairs(scan: Scan | null | undefined) {
  const scanId = scan?.id ?? null;
  const { data, error, loading, reload } = useAsync(scanId, async () => ({
    scanId,
    plans: await api.repairPlans(scanId ?? ""),
  }));
  const plans = data?.scanId === scanId ? data?.plans : undefined;
  const planFor = (finding: Finding) => plans?.find((plan) => plan.finding_ids.includes(finding.id));
  return { plans, planFor, error, loading: loading || (scanId !== null && !plans && !error), reload };
}
