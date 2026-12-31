import { ListOrdered, Play, WandSparkles, Wrench } from "lucide-react";
import { useState } from "react";
import { MasterDetail } from "@/components/MasterDetail";
import { PlanView } from "@/components/RepairPlanView";
import { Button, Empty, Loading, Notice, Panel, Prose, Segmented } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { useRepairs } from "@/hooks/useRepairs";
import { navigate } from "@/hooks/useRoute";
import { PageLayout } from "@/layouts/PageLayout";

type Show = "all" | "automatic" | "manual";

export function Fixes({ item }: { item: string | null }) {
  const { app, scan, target, runScan, job } = useApp();
  const { plans, error, loading, reload } = useRepairs(scan);
  const [show, setShow] = useState<Show>("all");
  const name = target ? (app.projects.find((p) => p.path === target)?.name ?? "this project") : "this computer";
  const visible = (plans ?? []).filter((plan) => show === "all" || plan.automatic === (show === "automatic"));
  const chosen = visible.find((plan) => plan.id === item);
  const selected = chosen ?? visible[0];
  return (
    <PageLayout
      title="Fixes"
      description={`Repairs for ${name}, in the order to do them. Nothing changes until you approve it.`}
      actions={
        plans?.some((plan) => plan.automatic) && (
          <Segmented
            label="Show"
            value={show}
            onChange={setShow}
            options={[
              { value: "all", label: "All" },
              { value: "automatic", label: "Done for you" },
              { value: "manual", label: "Steps to follow" },
            ]}
          />
        )
      }
    >
      {(scan === undefined || (loading && !plans)) && <Loading label="Preparing repairs" />}
      {scan === null && (
        <Panel>
          <Empty
            icon={Wrench}
            title="Scan first to see repairs"
            action={
              <Button variant="primary" icon={Play} busy={job !== null} onClick={() => runScan()}>
                {target ? "Diagnose project" : "Scan this computer"}
              </Button>
            }
          >
            Each problem that has a known fix gets its own plan here.
          </Empty>
        </Panel>
      )}
      {error && (
        <Notice tone="bad">
          {error}{" "}
          <button type="button" className="font-medium underline" onClick={reload}>
            Try again
          </button>
        </Notice>
      )}
      {plans && (
        <MasterDetail
          label="Repairs"
          items={visible}
          selected={selected}
          explicit={chosen !== undefined}
          getId={(plan) => plan.id}
          onSelect={(plan, replace) => navigate("fixes", plan?.id, replace)}
          renderItem={(plan) => {
            const Icon = plan.automatic ? WandSparkles : ListOrdered;
            return (
              <>
                <Icon
                  size={16}
                  className={`mt-0.5 shrink-0 ${plan.automatic ? "text-accent" : "text-muted"}`}
                  aria-hidden
                />
                <span className="min-w-0">
                  <span className="block">
                    <Prose text={plan.title} />
                  </span>
                  <span className="block text-xs text-muted">
                    {plan.automatic ? "Can be done for you" : "Steps to follow"}
                  </span>
                </span>
              </>
            );
          }}
          empty={
            <Empty icon={Wrench} title="Nothing to repair">
              {show === "all"
                ? "The last scan found no problems that have a known fix."
                : "There are no repairs of this kind."}
            </Empty>
          }
        >
          {selected && <PlanView key={selected.id} plan={selected} projectPath={target} />}
        </MasterDetail>
      )}
    </PageLayout>
  );
}
