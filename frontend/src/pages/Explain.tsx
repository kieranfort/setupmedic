import { MessageCircleQuestion } from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import { Steps } from "@/components/RepairPlanView";
import { useToast } from "@/components/Toast";
import { Button, DocsLink, Facts, Panel, Prose, Select, TextArea } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { modifier } from "@/hooks/useShortcuts";
import { PageLayout } from "@/layouts/PageLayout";
import { api } from "@/services/api";
import type { Confidence, ExplainResult, Explanation } from "@/types";

const certainty: Record<Confidence, string> = {
  confirmed: "Known error",
  probable: "Likely match",
  possible: "Possible match",
};

function ExplanationView({ item }: { item: Explanation }) {
  return (
    <Panel className="p-6 max-sm:p-4">
      <article className="space-y-6">
        <header>
          <p className="font-medium text-muted">{certainty[item.confidence]}</p>
          <h2 className="text-lg font-semibold">
            <Prose text={item.title} />
          </h2>
          <p className="mt-2 rounded-md bg-code px-3 py-2 font-mono text-xs break-words">{item.matched}</p>
          <p className="mt-3 max-w-prose">
            <Prose text={item.meaning} />
          </p>
        </header>
        <section>
          <h3 className="mb-1 font-semibold">Likely cause</h3>
          <p className="max-w-prose">
            <Prose text={item.likely_cause} />
          </p>
          <p className="mt-1 max-w-prose text-muted">
            <Prose text={item.why} />
          </p>
          {item.context.length > 0 && (
            <div className="mt-3">
              <Facts items={item.context} />
            </div>
          )}
        </section>
        <div className="grid gap-x-10 gap-y-6 lg:grid-cols-2">
          <section className="min-w-0">
            <h3 className="mb-2 font-semibold">Check that this is the cause</h3>
            <Steps steps={item.verify} />
          </section>
          <section className="min-w-0">
            <h3 className="mb-2 font-semibold">Fix it</h3>
            <Steps steps={item.next_steps} />
          </section>
        </div>
        {item.docs_url && <DocsLink url={item.docs_url} />}
      </article>
    </Panel>
  );
}

export function Explain() {
  const { app, target } = useApp();
  const toast = useToast();
  const [text, setText] = useState("");
  const [project, setProject] = useState(target ?? "");
  const [result, setResult] = useState<ExplainResult | null>(null);
  const [busy, setBusy] = useState(false);
  const field = useId();

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    try {
      setResult(await api.explain(text, project || null));
    } catch (error) {
      toast({ tone: "bad", message: error instanceof Error ? error.message : "The error couldn't be checked." });
    } finally {
      setBusy(false);
    }
  };

  return (
    <PageLayout
      title="Explain an error"
      description="Paste what your terminal printed. It's compared with a built-in list of common errors, and never leaves this computer."
    >
      <form onSubmit={submit}>
        <label htmlFor={field} className="sr-only">
          Error message
        </label>
        <TextArea
          id={field}
          data-search
          rows={7}
          spellCheck={false}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) void submit();
          }}
          placeholder={"Traceback (most recent call last):\n  …\nModuleNotFoundError: No module named 'requests'"}
          className="block max-h-96 min-h-36 resize-y font-mono text-xs leading-5"
        />
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button type="submit" variant="primary" busy={busy} disabled={!text.trim()} title={`${modifier}Enter`}>
            Explain
          </Button>
          {app.projects.length > 0 && (
            <Select
              label="Check it against a project"
              className="w-60"
              value={project}
              onChange={setProject}
              options={[
                { value: "", label: "Without a project" },
                ...app.projects.map((p) => ({ value: p.path, label: `Check against ${p.name}` })),
              ]}
            />
          )}
          {(text || result) && (
            <Button
              variant="quiet"
              onClick={() => {
                setText("");
                setResult(null);
              }}
            >
              Clear
            </Button>
          )}
        </div>
      </form>
      <div aria-live="polite" className="mt-8 space-y-4">
        {result?.explanations.map((item) => (
          <ExplanationView key={item.rule_id} item={item} />
        ))}
        {result && !result.recognised && (
          <div className="flex gap-3">
            <MessageCircleQuestion size={18} className="mt-0.5 shrink-0 text-muted" aria-hidden />
            <p className="max-w-prose">{result.message}</p>
          </div>
        )}
      </div>
    </PageLayout>
  );
}
