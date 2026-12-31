import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { App } from "@/App";
import { Failure, PROJECT, plans, projectScan, serve, state } from "@/test/server";
import type { AppState } from "@/types";

const user = userEvent.setup();

function open(hash = "", initial: AppState = state(), routes = {}) {
  window.location.hash = hash;
  const calls = serve(initial, routes);
  render(<App />);
  return { calls, sent: (method: string, path: string) => calls.filter((c) => c.method === method && c.path === path) };
}

const heading = (name: string | RegExp) => screen.findByRole("heading", { level: 1, name });
const settings = (values: Partial<AppState["settings"]>) => ({ settings: { ...state().settings, ...values } });
const onProject = () => sessionStorage.setItem("devdoctor-target", PROJECT);

test("the first run explains itself, scans, and shows what it found", async () => {
  const { sent } = open("", state({ ...settings({ onboarding_complete: false }), projects: [], latest_system_scan: null }));
  await heading("Find out why your code won't run");
  await user.click(screen.getByRole("button", { name: "Check this computer" }));
  await heading("Found 1 thing to look at");
  expect(sent("POST", "/scans")[0]?.body).toEqual({ kind: "system" });
  await user.click(screen.getByRole("button", { name: "See the results" }));
  await heading("1 thing to look at on this computer");
  expect(sent("PATCH", "/settings")[0]?.body).toEqual({ onboarding_complete: true });
});

test("the first run can be skipped without scanning", async () => {
  const { sent } = open("", state({ ...settings({ onboarding_complete: false }), projects: [], latest_system_scan: null }));
  await user.click(await screen.findByRole("button", { name: "Skip" }));
  await heading("Nothing has been checked yet");
  expect(sent("POST", "/scans")).toHaveLength(0);
});

test("the overview reports real counts and leads to the project", async () => {
  open();
  await heading("2 problems could stop shop from running");
  const row = screen.getByRole("row", { name: /^shop/ });
  expect(within(row).getAllByRole("cell").slice(0, 3).map((cell) => cell.textContent)).toEqual(["2", "0", "0"]);
  await user.click(screen.getByRole("button", { name: "See what to fix" }));
  await heading("shop");
  expect(screen.getByRole("heading", { name: "Isolated environments" })).toBeTruthy();
});

test("every request carries the header the server requires", async () => {
  const { calls } = open();
  await heading(/shop/);
  expect(calls.length).toBeGreaterThan(1);
  expect(calls.every((call) => call.headers["X-DevDoctor"] === "1")).toBe(true);
});

test("adding a folder that doesn't exist explains why, then a real one is scanned", async () => {
  const saved = { path: "/code/api", name: "api", types: [], used_at: new Date().toISOString() };
  const { sent } = open("#/projects", state({ projects: [] }), {
    "POST /projects": ({ body }: { body: { path: string } }) =>
      body.path === "/code/api" ? saved : new Failure(400, "That folder doesn't exist."),
  });
  await user.click(await screen.findByRole("button", { name: "Choose a project" }));
  const field = screen.getByRole("textbox", { name: "Or enter its path" });
  await user.type(field, "/nope{Enter}");
  await screen.findByText("That folder doesn't exist.");
  await user.clear(field);
  await user.type(field, "/code/api{Enter}");
  await waitFor(() => expect(sent("POST", "/scans")[0]?.body).toEqual({ kind: "project", project_path: "/code/api" }));
});

test("findings can be filtered, searched and opened with their evidence", async () => {
  onProject();
  open("#/diagnostics");
  await screen.findByRole("listbox", { name: "Findings" });
  const inList = (text: RegExp | string) => within(screen.getByRole("listbox", { name: "Findings" })).queryByText(text);
  expect(inList(/virtual environment/)).toBeTruthy();
  expect(screen.getByText(".venv, venv")).toBeTruthy();
  await user.type(screen.getByRole("searchbox", { name: "Search findings" }), "packages");
  await waitFor(() => expect(inList("The project has no virtual environment")).toBeNull());
  await user.clear(screen.getByRole("searchbox", { name: "Search findings" }));
  await user.selectOptions(screen.getByRole("combobox", { name: "Category" }), "node");
  expect(inList("The project has no virtual environment")).toBeNull();
  await user.selectOptions(screen.getByRole("combobox", { name: "Severity" }), "low");
  await user.click(await screen.findByRole("button", { name: "Clear filters" }));
  expect(inList(/virtual environment/)).toBeTruthy();
});

test("a repair changes nothing until it's approved, and then shows the verification", async () => {
  onProject();
  const { sent } = open("#/fixes/venv");
  await screen.findByRole("heading", { name: "Create a virtual environment" });
  await user.click(screen.getByRole("button", { name: "Make this change…" }));
  const dialog = screen.getByRole("dialog");
  expect(within(dialog).getByText("python3 -m venv .venv")).toBeTruthy();
  await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
  expect(sent("POST", "/repairs/apply")).toHaveLength(0);

  await user.click(screen.getByRole("button", { name: "Make this change…" }));
  await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Approve" }));
  await screen.findByText("Fixed and verified");
  expect(sent("POST", "/repairs/apply")[0]?.body).toEqual({
    project_path: PROJECT,
    plan_id: "venv",
    fingerprint: plans[0]?.fingerprint,
    approved: true,
  });
  await user.click(screen.getByRole("button", { name: "Done" }));
  await screen.findByText("Nothing to repair");
});

test("a manual repair shows its steps and offers no automatic change", async () => {
  onProject();
  open("#/fixes/npm");
  await screen.findByRole("heading", { name: "Install the Node packages" });
  expect(screen.getByText("npm install")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Make this change…" })).toBeNull();
});

test("repairs are turned off when running as an administrator", async () => {
  onProject();
  open("#/fixes/venv", state({ can_repair: false }));
  const button = await screen.findByRole<HTMLButtonElement>("button", { name: "Make this change…" });
  expect(button.disabled).toBe(true);
});

test("settings are saved, and the theme applies straight away", async () => {
  const { sent } = open("#/settings");
  await user.click(await screen.findByRole("radio", { name: "Dark" }));
  await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"));
  await user.click(screen.getByRole("switch", { name: "Look for known vulnerabilities online" }));
  expect(sent("PATCH", "/settings").map((call) => call.body)).toEqual([{ theme: "dark" }, { network_checks: true }]);
});

test("a setting that can't be saved goes back to how it was", async () => {
  open("#/settings", state(), { "PATCH /settings": new Failure(500, "The disk is full.") });
  const toggle = await screen.findByRole("switch", { name: "Save scans" });
  await user.click(toggle);
  await screen.findByText("The disk is full.");
  expect(toggle.getAttribute("aria-checked")).toBe("true");
});

test("clearing history asks first", async () => {
  const { sent } = open("#/settings", state(), { "DELETE /scans": { message: "History cleared." } });
  await user.click(await screen.findByRole("button", { name: "Clear history…" }));
  expect(sent("DELETE", "/scans")).toHaveLength(0);
  await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Clear history" }));
  await screen.findByText("History cleared.");
});

test("history shows what was resolved, and past scans can be opened and deleted", async () => {
  const summary = {
    id: "scan-project",
    kind: "project",
    target: PROJECT,
    name: "shop",
    started_at: new Date().toISOString(),
    counts: projectScan.counts,
    new_findings: [],
    resolved_findings: [{ id: "x", title: "Git isn't installed" }],
  };
  const { sent } = open("#/history", state(), {
    "GET /scans": [summary],
    "GET /scans/scan-project": projectScan,
    "DELETE /scans/scan-project": {},
  });
  await user.click(await screen.findByRole("button", { name: /Resolved: Git isn't installed/ }));
  await heading("shop");
  await user.click(screen.getByRole("button", { name: "Delete this scan" }));
  expect(sent("DELETE", "/scans/scan-project")).toHaveLength(0);
  await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
  await heading("History");
  expect(sent("DELETE", "/scans/scan-project")).toHaveLength(1);
});

test("an error message is explained, including against a project", async () => {
  onProject();
  const { sent } = open("#/explain", state(), {
    "POST /explain": { recognised: false, explanations: [], message: "This error isn't in the list." },
  });
  await user.type(await screen.findByRole("textbox", { name: "Error message" }), "Strange failure");
  await user.click(screen.getByRole("button", { name: "Explain" }));
  await screen.findByText("This error isn't in the list.");
  expect(sent("POST", "/explain")[0]?.body).toEqual({ text: "Strange failure", project_path: PROJECT });
});

test("the keyboard opens pages, search and scans, but not while typing", async () => {
  const { sent } = open();
  await heading(/shop/);
  await user.keyboard("2");
  await heading("Environment");
  await user.keyboard("/");
  const search = screen.getByRole("searchbox", { name: "Find a tool" });
  expect(document.activeElement).toBe(search);
  await user.keyboard("r1");
  expect(sent("POST", "/scans")).toHaveLength(0);
  search.blur();
  await user.keyboard("{Control>}k{/Control}");
  await user.type(screen.getByRole("combobox", { name: /Search pages/ }), "history");
  await user.keyboard("{Enter}");
  await heading("History");
});

test("a stopped server is explained, with a way to retry", async () => {
  open("", state(), { "GET /state": new Failure(401, "Open the link from your terminal.") });
  await heading("DevSetup Doctor couldn't start");
  expect(screen.getByText("Open the link from your terminal.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});
