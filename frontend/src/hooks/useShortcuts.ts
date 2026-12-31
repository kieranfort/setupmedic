import { useEffect, useRef } from "react";

export const isMac = /Mac|iPhone|iPad/.test(navigator.userAgent);
export const modifier = isMac ? "⌘" : "Ctrl+";

type Handlers = Record<string, () => void>;

const typing = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName));

/** Keys are single characters, or "mod+k" for Command (macOS) or Control. */
export function useShortcuts(handlers: Handlers) {
  const current = useRef(handlers);
  current.current = handlers;
  useEffect(() => {
    const listen = (event: KeyboardEvent) => {
      const mod = isMac ? event.metaKey : event.ctrlKey;
      const key = `${mod ? "mod+" : ""}${event.key.toLowerCase()}`;
      const handler = current.current[key];
      if (!handler || event.altKey || event.repeat) return;
      if (!mod && (event.metaKey || event.ctrlKey)) return;
      // Plain letters must never interrupt typing or act behind a dialog.
      if (!mod && (typing(event.target) || document.querySelector("dialog[open]"))) return;
      event.preventDefault();
      handler();
    };
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);
}
