import { FolderOpen } from "lucide-react";
import { type FormEvent, useId, useState } from "react";
import { Dialog } from "@/components/Dialog";
import { Button, Notice, TextInput } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import type { SavedProject } from "@/types";

export function AddProject({
  onAdded,
  onClose,
}: {
  onAdded: (project: SavedProject) => void;
  onClose: () => void;
}) {
  const { app, addProject, pickProject } = useApp();
  const [path, setPath] = useState("");
  const [busy, setBusy] = useState<"picker" | "path" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const field = useId();

  const attempt = async (kind: "picker" | "path", action: () => Promise<SavedProject | null>) => {
    setBusy(kind);
    setError(null);
    try {
      const project = await action();
      if (project) {
        onClose();
        onAdded(project);
        return;
      }
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "That folder couldn't be added.");
    }
    setBusy(null);
  };

  const browse = () =>
    attempt("picker", async () => {
      const { project, available } = await pickProject();
      if (!available) throw new Error("This system has no folder chooser available. Enter the path below instead.");
      return project;
    });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void attempt("path", () => addProject(path));
  };

  const example = app.system.os === "windows" ? "C:\\Users\\you\\code\\my-app" : "~/code/my-app";
  return (
    <Dialog title="Choose a project" onClose={onClose}>
      <p className="text-muted">
        Pick the folder that contains the project's configuration files, such as package.json or pyproject.toml.
      </p>
      <div className="mt-4">
        <Button variant="primary" icon={FolderOpen} busy={busy === "picker"} disabled={busy !== null} onClick={browse}>
          {busy === "picker" ? "Waiting for you to choose" : "Choose a folder…"}
        </Button>
        {busy === "picker" && <p className="mt-2 text-muted">The folder window may be behind your browser.</p>}
      </div>
      <form onSubmit={submit} className="mt-6">
        <label htmlFor={field} className="mb-1.5 block font-medium">
          Or enter its path
        </label>
        <div className="flex gap-2">
          <TextInput
            id={field}
            value={path}
            onChange={(event) => setPath(event.target.value)}
            placeholder={example}
            spellCheck={false}
            autoCapitalize="off"
            autoComplete="off"
            className="font-mono text-xs"
          />
          <Button type="submit" busy={busy === "path"} disabled={!path.trim() || busy !== null}>
            Add
          </Button>
        </div>
      </form>
      {error && (
        <div className="mt-4">
          <Notice tone="bad">{error}</Notice>
        </div>
      )}
    </Dialog>
  );
}
