import { ArrowLeft } from "lucide-react";
import { type KeyboardEvent, type ReactNode, useRef } from "react";
import { cx, IconButton, Panel } from "@/components/ui";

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
  onSelect: (item: T | null) => void;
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
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const index = items.findIndex((item) => getId(item) === current) + step;
    const next = items[Math.max(0, Math.min(items.length - 1, index))];
    if (!next) return;
    onSelect(next);
    list.current?.querySelector<HTMLElement>(`[data-id="${CSS.escape(getId(next))}"]`)?.focus();
  };

  if (items.length === 0) return <Panel>{empty}</Panel>;
  return (
    <Panel className="grid overflow-hidden md:min-h-[26rem] md:grid-cols-[minmax(15rem,20rem)_minmax(0,1fr)]">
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
              onClick={() => onSelect(item)}
              className={cx(
                "flex w-full items-start gap-2.5 rounded-md px-2.5 py-2 text-left transition-colors duration-75 focus-visible:-outline-offset-2",
                active ? "bg-selected max-md:bg-transparent" : "hover:bg-hover",
              )}
            >
              {renderItem(item)}
            </button>
          );
        })}
      </div>
      <div className={cx("max-h-[calc(100vh-15rem)] min-h-full overflow-y-auto p-6 max-md:max-h-none max-md:p-4", !explicit && "max-md:hidden")}>
        <div className="mb-2 md:hidden">
          <IconButton icon={ArrowLeft} label="Back to the list" onClick={() => onSelect(null)} />
        </div>
        {children}
      </div>
    </Panel>
  );
}
