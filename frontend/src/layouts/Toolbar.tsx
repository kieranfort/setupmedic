import { ChevronsUpDown, FolderClosed, FolderOpen, Laptop, Menu as MenuIcon, Play, Search } from "lucide-react";
import { ProgressBar, progressText } from "@/components/ScanProgress";
import { Button, controlHeight, cx, IconButton, Menu, MenuItem } from "@/components/ui";
import { useApp } from "@/hooks/useApp";
import { modifier } from "@/hooks/useShortcuts";

export function Toolbar({
  onAddProject,
  onOpenMenu,
  onOpenPalette,
}: {
  onAddProject: () => void;
  onOpenMenu: () => void;
  onOpenPalette: () => void;
}) {
  const { app, target, setTarget, job, runScan } = useApp();
  const project = app.projects.find((p) => p.path === target);
  return (
    <header className="relative flex h-13 shrink-0 items-center gap-2 border-b border-line px-4 max-sm:gap-1 max-sm:px-3">
      <IconButton icon={MenuIcon} label="Open navigation" onClick={onOpenMenu} className="lg:hidden" />
      <Menu
        label="What to check"
        trigger={(props) => (
          <button
            type="button"
            {...props}
            className={cx(
              controlHeight,
              "flex max-w-full min-w-0 items-center gap-2 rounded-md px-2.5 font-medium transition-colors hover:bg-hover aria-expanded:bg-hover",
            )}
          >
            {target ? (
              <FolderClosed size={15} className="shrink-0 text-muted" aria-hidden />
            ) : (
              <Laptop size={15} className="shrink-0 text-muted" aria-hidden />
            )}
            <span className="sr-only">Checking: </span>
            <span className="truncate">{project?.name ?? "This computer"}</span>
            <ChevronsUpDown size={13} className="shrink-0 text-muted" aria-hidden />
          </button>
        )}
      >
        {(close) => {
          const choose = (next: string | null) => {
            close();
            setTarget(next);
          };
          return (
            <>
              <MenuItem icon={Laptop} checked={target === null} onSelect={() => choose(null)}>
                This computer
              </MenuItem>
              {app.projects.length > 0 && <div className="mx-2.5 my-1 h-px bg-line" />}
              {app.projects.map((item) => (
                <MenuItem
                  key={item.path}
                  icon={FolderClosed}
                  checked={item.path === target}
                  detail={item.path}
                  onSelect={() => choose(item.path)}
                >
                  {item.name}
                </MenuItem>
              ))}
              <div className="mx-2.5 my-1 h-px bg-line" />
              <MenuItem
                icon={FolderOpen}
                onSelect={() => {
                  close();
                  onAddProject();
                }}
              >
                Choose a project…
              </MenuItem>
            </>
          );
        }}
      </Menu>
      <p role="status" className="min-w-0 flex-1 truncate text-right text-muted max-md:sr-only">
        {job && progressText(job)}
      </p>
      <div className="flex-1 md:hidden" />
      <button
        type="button"
        onClick={onOpenPalette}
        className={cx(
          controlHeight,
          "flex items-center gap-2 rounded-md px-2.5 text-muted transition-colors hover:bg-hover hover:text-ink",
        )}
      >
        <Search size={15} aria-hidden />
        <span className="max-sm:sr-only">Search</span>
        <kbd className="font-sans text-xs max-sm:hidden">{modifier}K</kbd>
      </button>
      <Button icon={Play} busy={job !== null} onClick={() => runScan()}>
        {job ? "Scanning" : target ? "Diagnose" : "Scan"}
      </Button>
      {job && (
        <div className="absolute inset-x-0 -bottom-px">
          <ProgressBar job={job} edge />
        </div>
      )}
    </header>
  );
}
