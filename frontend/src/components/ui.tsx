import { Check, ChevronDown, Copy, ExternalLink, LoaderCircle, type LucideIcon, Search } from "lucide-react";
import {
  type ButtonHTMLAttributes,
  type ComponentProps,
  Fragment,
  type ReactNode,
  type Ref,
  useEffect,
  useId,
  useRef,
  useState,
} from "react";
import { useToast } from "@/components/Toast";

export const cx = (...names: (string | false | null | undefined)[]) => names.filter(Boolean).join(" ");

// Buttons

const variants = {
  primary: "bg-accent-fill text-white hover:bg-accent-fill-hover",
  secondary: "border border-line-strong bg-surface text-ink hover:bg-hover",
  quiet: "quiet text-muted hover:bg-hover hover:text-ink",
  danger: "border border-line-strong bg-surface text-bad hover:bg-bad-soft",
  "danger-solid": "bg-bad-fill text-white hover:bg-bad-fill-hover",
};

export const controlHeight = "h-8";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof variants;
  icon?: LucideIcon;
  busy?: boolean;
  ref?: Ref<HTMLButtonElement>;
}

export function Button({
  variant = "secondary",
  icon: Icon,
  busy = false,
  className,
  children,
  disabled,
  ...props
}: ButtonProps) {
  return (
    <button
      type="button"
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      className={cx(
        controlHeight,
        "inline-flex shrink-0 items-center justify-center gap-1.5 rounded-md px-3 font-medium whitespace-nowrap select-none",
        "transition-[background-color,transform] active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50",
        variants[variant],
        className,
      )}
      {...props}
    >
      {busy ? <Spinner /> : Icon && <Icon size={15} strokeWidth={2} aria-hidden />}
      {children}
    </button>
  );
}

export function IconButton({
  icon: Icon,
  label,
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={cx(
        "inline-flex size-7 shrink-0 items-center justify-center rounded-md text-muted transition-colors",
        "hover:bg-hover hover:text-ink active:scale-95 disabled:pointer-events-none disabled:opacity-50",
        className,
      )}
      {...props}
    >
      <Icon size={15} aria-hidden />
    </button>
  );
}

export const Spinner = ({ size = 15 }: { size?: number }) => (
  <LoaderCircle size={size} className="shrink-0 animate-spin" aria-hidden />
);

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 1600);
    return () => clearTimeout(timer);
  }, [copied]);
  return (
    <IconButton
      icon={copied ? Check : Copy}
      label={copied ? "Copied" : label}
      onClick={() => {
        navigator.clipboard.writeText(text).then(
          () => setCopied(true),
          () => toast({ tone: "bad", message: "Your browser didn't allow copying. Select the text instead." }),
        );
      }}
    />
  );
}

export function DocsLink({ url, children = "Documentation" }: { url: string; children?: ReactNode }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 text-accent underline-offset-3 hover:underline"
    >
      {children}
      <ExternalLink size={12} aria-hidden />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}

// Text

/** The engine marks commands and file names with backticks. */
export function Prose({ text }: { text: string }) {
  return text.split(/`([^`\n]+)`/).map((part, index) =>
    index % 2 ? (
      <code key={index} className="rounded-sm bg-code px-1 py-px font-mono text-[0.92em] break-words">
        {part}
      </code>
    ) : (
      <Fragment key={index}>{part}</Fragment>
    ),
  );
}

export function SectionTitle({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-2.5 flex min-h-7 items-center justify-between gap-4">
      <h2 className="text-lg font-semibold">{children}</h2>
      {aside && <div className="[&>.quiet]:-mr-3">{aside}</div>}
    </div>
  );
}

export function Command({ children }: { children: string }) {
  return (
    <div className="flex items-start gap-2 rounded-md bg-code py-1 pr-1 pl-3">
      <code className="min-w-0 flex-1 py-1 font-mono text-xs break-words whitespace-pre-wrap">{children}</code>
      <CopyButton text={children} label="Copy command" />
    </div>
  );
}

export function Diff({ text }: { text: string }) {
  return (
    <pre className="overflow-x-auto rounded-md bg-code py-2 font-mono text-xs leading-5">
      {text.split("\n").map((line, index) => {
        const header = /^(---|\+\+\+|@@)/.test(line);
        const added = !header && line.startsWith("+");
        const removed = !header && line.startsWith("-");
        return (
          <div
            key={index}
            className={cx(
              "min-w-max px-3",
              header && "text-muted",
              added && "bg-ok-soft text-ok",
              removed && "bg-bad-soft text-bad",
            )}
          >
            {line || " "}
          </div>
        );
      })}
    </pre>
  );
}

export function Facts({ items, narrow }: { items: { label: string; value: ReactNode }[]; narrow?: boolean }) {
  return (
    <dl
      className={cx(
        "grid gap-x-5 gap-y-1.5",
        narrow
          ? "grid-cols-[6rem_minmax(0,1fr)]"
          : "grid-cols-[minmax(7rem,11rem)_minmax(0,1fr)] max-sm:grid-cols-1 max-sm:gap-y-0",
      )}
    >
      {items.map(({ label, value }, index) => (
        <Fragment key={`${label}-${index}`}>
          <dt className="break-words text-muted">{label}</dt>
          <dd className="min-w-0 break-words max-sm:mb-2">{value}</dd>
        </Fragment>
      ))}
    </dl>
  );
}

// Surfaces

export function Panel({ className, ...props }: ComponentProps<"div">) {
  return <div className={cx("rounded-lg border border-line bg-surface shadow-panel", className)} {...props} />;
}

export function Empty({
  icon: Icon,
  title,
  children,
  action,
}: {
  icon: LucideIcon;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center px-6 py-16 text-center">
      <Icon size={26} strokeWidth={1.5} className="text-muted" aria-hidden />
      <h2 className="mt-4 text-lg font-semibold">{title}</h2>
      {children && <p className="mt-1 max-w-sm text-muted">{children}</p>}
      {action && <div className="mt-5 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <div role="status" className="animate-wait flex items-center justify-center gap-2 py-16 text-muted">
      <Spinner />
      {label}
    </div>
  );
}

export function Notice({ tone, children }: { tone: "ok" | "warn" | "bad"; children: ReactNode }) {
  const tones = { ok: "bg-ok-soft text-ok", warn: "bg-warn-soft text-warn", bad: "bg-bad-soft text-bad" };
  return (
    <div role="status" className={cx("rounded-md px-3.5 py-2.5", tones[tone])}>
      {children}
    </div>
  );
}

// Inputs

const field =
  "rounded-md border border-line-strong bg-surface text-ink placeholder:text-muted transition-colors hover:border-muted";

export function TextInput({ className, ...props }: ComponentProps<"input">) {
  return <input className={cx(field, controlHeight, "w-full px-2.5", className)} {...props} />;
}

export function TextArea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cx(field, "w-full px-3 py-2.5", className)} {...props} />;
}

/** Cut from the start when it doesn't fit, because the end is what tells paths apart. */
export function PathText({ path, className }: { path: string; className?: string }) {
  return (
    <span title={path || undefined} className={cx("truncate text-left font-mono text-xs text-muted [direction:rtl]", className)}>
      <bdi>{path}</bdi>
    </span>
  );
}

export function SearchInput({
  value,
  onChange,
  label,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
  className?: string;
}) {
  return (
    <div className={cx("relative", className)}>
      <Search size={14} className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-muted" aria-hidden />
      <TextInput
        type="search"
        data-search
        aria-label={label}
        placeholder={label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key !== "Escape") return;
          if (value) onChange("");
          else event.currentTarget.blur();
        }}
        className="pl-8 [&::-webkit-search-cancel-button]:hidden"
      />
    </div>
  );
}

export function Select<T extends string | number>({
  value,
  onChange,
  options,
  label,
  className,
}: {
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string }[];
  label: string;
  className?: string;
}) {
  return (
    <div className={cx("relative", className)}>
      <select
        aria-label={label}
        value={value}
        onChange={(event) => {
          const chosen = options.find((option) => String(option.value) === event.target.value);
          if (chosen) onChange(chosen.value);
        }}
        className={cx(field, controlHeight, "w-full appearance-none truncate pr-8 pl-2.5")}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown
        size={14}
        className="pointer-events-none absolute top-1/2 right-2.5 -translate-y-1/2 text-muted"
        aria-hidden
      />
    </div>
  );
}

export function Segmented<T extends string>({
  value,
  onChange,
  options,
  label,
}: {
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string }[];
  label: string;
}) {
  const name = useId();
  return (
    <fieldset className={cx("inline-flex max-w-full shrink-0 rounded-md bg-selected p-0.5", controlHeight)}>
      <legend className="sr-only">{label}</legend>
      {options.map((option) => (
        <label
          key={option.value}
          className={cx(
            "flex items-center rounded-[6px] px-2.5 whitespace-nowrap transition-colors has-focus-visible:outline-2 has-focus-visible:outline-accent",
            option.value === value ? "bg-raised font-medium shadow-[0_1px_2px_rgb(0_0_0/0.12)]" : "text-muted hover:text-ink",
          )}
        >
          <input
            type="radio"
            name={name}
            className="sr-only"
            checked={option.value === value}
            onChange={() => onChange(option.value)}
          />
          {option.label}
        </label>
      ))}
    </fieldset>
  );
}

export function Switch({
  checked,
  onChange,
  labelledBy,
  describedBy,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  labelledBy: string;
  describedBy?: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-labelledby={labelledBy}
      aria-describedby={describedBy}
      onClick={() => onChange(!checked)}
      className={cx(
        "relative h-5.5 w-9.5 shrink-0 rounded-full transition-colors",
        checked ? "bg-accent-fill" : "bg-line-strong",
      )}
    >
      <span
        className={cx(
          "absolute top-0.5 left-0.5 size-4.5 rounded-full bg-white shadow-[0_1px_2px_rgb(0_0_0/0.25)] transition-transform",
          checked && "translate-x-4",
        )}
      />
    </button>
  );
}

// Menus

export function Menu({
  trigger,
  label,
  children,
  align = "left",
}: {
  trigger: (props: { onClick: () => void; "aria-expanded": boolean; "aria-haspopup": "menu" }) => ReactNode;
  label: string;
  children: (close: () => void) => ReactNode;
  align?: "left" | "right";
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const items = () => [...(root.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]') ?? [])];
    (items().find((item) => item.getAttribute("aria-checked") === "true") ?? items()[0])?.focus();
    const press = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape" || event.key === "Tab") {
        setOpen(false);
        if (event.key === "Escape") root.current?.querySelector<HTMLElement>("[aria-haspopup]")?.focus();
      }
      const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
      const all = items();
      if (step) all.at((all.indexOf(document.activeElement as HTMLElement) + step) % all.length)?.focus();
      if (event.key === "Home") all[0]?.focus();
      if (event.key === "End") all.at(-1)?.focus();
      if (step || event.key === "Home" || event.key === "End") event.preventDefault();
    };
    document.addEventListener("pointerdown", press);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("pointerdown", press);
      document.removeEventListener("keydown", key);
    };
  }, [open]);

  return (
    <div ref={root} className="relative max-w-72 min-w-0">
      {trigger({ onClick: () => setOpen((value) => !value), "aria-expanded": open, "aria-haspopup": "menu" })}
      {open && (
        <div
          role="menu"
          aria-label={label}
          className={cx(
            "animate-arrive absolute top-full z-30 mt-1.5 max-h-[60vh] w-72 max-w-[calc(100vw-2rem)] overflow-y-auto rounded-lg bg-raised p-1 shadow-float",
            align === "right" ? "right-0 origin-top-right" : "left-0 origin-top-left",
          )}
        >
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}

export function MenuItem({
  icon: Icon,
  checked,
  detail,
  children,
  onSelect,
}: {
  icon?: LucideIcon;
  checked?: boolean;
  detail?: string;
  children: ReactNode;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      role={checked === undefined ? "menuitem" : "menuitemradio"}
      aria-checked={checked}
      tabIndex={-1}
      onClick={onSelect}
      className="flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-left outline-none hover:bg-hover focus:bg-hover"
    >
      {Icon && <Icon size={15} className="shrink-0 text-muted" aria-hidden />}
      <span className="min-w-0 flex-1">
        <span className="block truncate">{children}</span>
        {detail && <span className="block truncate text-xs text-muted">{detail}</span>}
      </span>
      {checked && <Check size={15} className="shrink-0 text-accent" aria-hidden />}
    </button>
  );
}
