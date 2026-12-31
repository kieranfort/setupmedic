import { ArrowLeft } from "lucide-react";
import { type KeyboardEvent, type ReactNode, useEffect, useRef } from "react";
import { Button, cx, Panel } from "@/components/ui";

/** A list beside its selected item. On small screens they take turns. */
export function MasterDetail<T>({
  items,
  selected,
  getId,
  onSelect,
  renderItem,
  children,
  label,
  explicit,
  empty,
}: {
  items: T[];
  selected: T | undefined;
  getId: (item: T) => string;
  /** `replace` is set while browsing, so Back leaves the list in one step. */
  onSelect: (item: T | null, replace?: boolean) => void;
  renderItem: (item: T) => ReactNode;
  children: ReactNode;
  label: string;
  /** Whether the user chose the selected item, rather than it being the default. */
  explicit: boolean;
  empty: ReactNode;
}) {
  const list = useRef<HTMLDivElement>(null);
  const current = selected ? getId(selected) : null;

  const onKeyDown = (event: KeyboardEvent) => {
    // Counted from the focused row, which is up to date even when keys repeat.
    const focused = (event.target as HTMLElement).closest<HTMLElement>("[data-id]")?.dataset.id;
    const index = items.findIndex((item) => getId(item) === focused);
    const last = items.length - 1;
    const to = { ArrowDown: Math.min(last, index + 1), ArrowUp: Math.max(0, index - 1), Home: 0, End: last }[event.key];
    const next = to === undefined ? undefined : items[to];
    if (!next) return;
    event.preventDefault();
    onSelect(next, true);
    list.current?.querySelector<HTMLElement>(`[data-id="${CSS.escape(getId(next))}"]`)?.focus();
  };

  // On small screens the list and the detail replace each other, so focus follows.
  const back = useRef<HTMLButtonElement>(null);
  const wasExplicit = useRef(explicit);
  useEffect(() => {
    if (wasExplicit.current === explicit) return;
    wasExplicit.current = explicit;
    if (explicit) {
      if (back.current?.offsetParent) back.current.focus();
    } else if (document.activeElement === document.body) {
      list.current?.querySelector<HTMLElement>('[tabindex="0"]')?.focus();
    }
  }, [explicit]);

  if (items.length === 0) return <Panel>{empty}</Panel>;
  return (
    <Panel className="grid overflow-hidden md:min-h-[28rem] md:grid-cols-[minmax(15rem,21rem)_minmax(0,1fr)]">
      <div
        ref={list}
        role="listbox"
        aria-label={label}
        onKeyDown={onKeyDown}
        className={cx(
          "max-h-[calc(100vh-15rem)] min-h-full space-y-0.5 overflow-y-auto border-line p-1.5 max-md:max-h-none md:border-r",
          explicit && "max-md:hidden",
        )}
      >
        {items.map((item) => {
          const id = getId(item);
          const active = id === current;
          return (
            <button
              key={id}
              type="button"
              role="option"
              aria-selected={active}
              data-id={id}
              tabIndex={active ? 0 : -1}
              onClick={() => onSelect(item, explicit)}
              className={cx(
                "flex w-full items-start gap-2.5 rounded-md px-2.5 py-2 text-left transition-colors focus-visible:-outline-offset-2",
                active ? "bg-selected max-md:bg-transparent" : "hover:bg-hover",
              )}
            >
              {renderItem(item)}
            </button>
          );
        })}
      </div>
      <div className={cx("max-h-[calc(100vh-15rem)] min-h-full overflow-y-auto p-6 max-md:max-h-none max-md:p-4", !explicit && "max-md:hidden")}>
        <div className="mb-3 md:hidden">
          <Button ref={back} variant="quiet" icon={ArrowLeft} className="-ml-3" onClick={() => onSelect(null)}>
            {label}
          </Button>
        </div>
        <div key={current} className="animate-appear">
          {children}
        </div>
      </div>
    </Panel>
  );
}
