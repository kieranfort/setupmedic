import { Dialog } from "@/components/Dialog";
import { modifier } from "@/hooks/useShortcuts";

const shortcuts: [string, string][] = [
  [`${modifier}K`, "Search everything"],
  ["R", "Scan what's selected"],
  ["E", "Explain an error"],
  ["1 to 8", "Go to a page in the sidebar"],
  ["/", "Search the current page"],
  ["↑ and ↓", "Move through a list"],
  ["?", "Show this list"],
];

export function ShortcutsHelp({ onClose }: { onClose: () => void }) {
  return (
    <Dialog title="Keyboard shortcuts" onClose={onClose}>
      <dl className="divide-y divide-line">
        {shortcuts.map(([keys, action]) => (
          <div key={keys} className="flex justify-between gap-6 py-2">
            <dt>{action}</dt>
            <dd className="font-medium text-muted">{keys}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-3 text-muted">You can turn the single-key ones off in Settings.</p>
    </Dialog>
  );
}
