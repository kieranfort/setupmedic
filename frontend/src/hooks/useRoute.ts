import { useSyncExternalStore } from "react";

export const pages = [
  "overview",
  "environment",
  "projects",
  "diagnostics",
  "fixes",
  "history",
  "settings",
  "explain",
] as const;
export type Page = (typeof pages)[number];

export interface Route {
  page: Page;
  /** A finding, plan, scan or project, depending on the page. */
  item: string | null;
}

export const href = (page: Page, item?: string | null) => `#/${page}${item ? `/${encodeURIComponent(item)}` : ""}`;

export function navigate(page: Page, item?: string | null, replace = false) {
  if (replace) window.location.replace(href(page, item));
  else window.location.hash = href(page, item);
}

export function parseRoute(hash: string): Route {
  const [page = "", item = ""] = hash.replace(/^#\/?/, "").split("/");
  let decoded: string | null = null;
  try {
    decoded = item ? decodeURIComponent(item) : null;
  } catch {
    decoded = null;
  }
  const known = pages.find((name) => name === page);
  return known ? { page: known, item: decoded } : { page: "overview", item: null };
}

function subscribe(listener: () => void) {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

export function useRoute(): Route {
  return parseRoute(useSyncExternalStore(subscribe, () => window.location.hash));
}
