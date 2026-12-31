import { CircleCheck, CircleX, X } from "lucide-react";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from "react";

interface Toast {
  id: number;
  tone: "ok" | "bad";
  message: string;
}

const ToastContext = createContext<(toast: Omit<Toast, "id">) => void>(() => {});

export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(0);
  const dismiss = useCallback((id: number) => setToasts((all) => all.filter((t) => t.id !== id)), []);
  const show = useCallback(
    (toast: Omit<Toast, "id">) => {
      const id = next.current++;
      setToasts((all) => [...all.slice(-2), { ...toast, id }]);
      // Problems stay until they're dismissed, so they can't be missed.
      if (toast.tone === "ok") setTimeout(() => dismiss(id), 4000);
    },
    [dismiss],
  );
  // A popover opened last sits above any open dialog.
  const region = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = region.current;
    if (!element?.showPopover) return;
    if (element.matches(":popover-open")) element.hidePopover();
    if (toasts.length) element.showPopover();
  }, [toasts]);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div
        ref={region}
        popover="manual"
        aria-live="polite"
        className="pointer-events-none fixed inset-auto right-4 bottom-4 z-50 m-0 w-88 max-w-[calc(100vw-2rem)] flex-col gap-2 overflow-visible bg-transparent p-0 text-ink open:flex"
      >
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className="animate-arrive pointer-events-auto flex items-start gap-2.5 rounded-lg bg-raised py-2.5 pr-2 pl-3.5 shadow-float"
          >
            {toast.tone === "ok" ? (
              <CircleCheck size={16} className="mt-1 shrink-0 text-ok" aria-hidden />
            ) : (
              <CircleX size={16} className="mt-1 shrink-0 text-bad" aria-hidden />
            )}
            <p className="min-w-0 flex-1 py-0.5 break-words">{toast.message}</p>
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => dismiss(toast.id)}
              className="inline-flex size-6 shrink-0 items-center justify-center rounded-md text-muted hover:bg-hover hover:text-ink"
            >
              <X size={14} aria-hidden />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
