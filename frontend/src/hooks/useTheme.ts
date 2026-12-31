import type { Theme } from "@/types";

/** Applies a theme and, for "system", follows changes. Returns a cleanup. */
export function applyTheme(theme: Theme): () => void {
  try {
    localStorage.setItem("setupmedic-theme", theme);
  } catch {
    // Only needed to avoid a flash on the next load.
  }
  const query = window.matchMedia("(prefers-color-scheme: dark)");
  const update = () => {
    const dark = theme === "dark" || (theme === "system" && query.matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  };
  update();
  if (theme !== "system") return () => {};
  query.addEventListener("change", update);
  return () => query.removeEventListener("change", update);
}
