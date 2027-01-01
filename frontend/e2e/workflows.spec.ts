import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Page } from "@playwright/test";
import { expect, test } from "./app";

const findings = (page: Page) => page.getByRole("listbox", { name: "Findings" }).getByRole("option");
const repairs = (page: Page) => page.getByRole("listbox", { name: "Repairs" }).getByRole("option");
const go = (page: Page, hash: string) => page.evaluate((to) => (location.hash = to), hash);

test("the whole rescue, from first launch to a restart", async ({ app, page }) => {
  await app.start();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Find out why your code won't run");
  await page.getByRole("button", { name: /^Check this/ }).click();
  await expect(page.getByText("Node.js 20.19.0 is no longer supported")).toBeVisible();
  await page.getByRole("button", { name: "Choose a project" }).click();
  await page.getByLabel("Or enter its path").fill(app.project("shop"));
  await page.keyboard.press("Enter");

  // Diagnosis, then one finding.
  await expect(page.getByText("The project has no virtual environment")).toBeVisible();
  await app.nav("Diagnostics").click();
  await findings(page).filter({ hasText: "ignored by Git" }).click();
  await expect(page.getByRole("heading", { name: "Why this matters" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Evidence" })).toBeVisible();

  // Preview and cancel: nothing changes.
  const ignore = join(app.project("shop"), ".gitignore");
  await page.getByRole("button", { name: "Review the repair" }).click();
  await page.getByRole("button", { name: /^Make this change/ }).click();
  await expect(page.getByRole("dialog")).toContainText("+node_modules/");
  await page.getByRole("button", { name: "Cancel" }).click();
  expect(readFileSync(ignore, "utf8")).toBe("dist/\n");

  // Approve: the file changes and the result is verified.
  await page.getByRole("button", { name: /^Make this change/ }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Fixed and verified")).toBeVisible();
  expect(readFileSync(ignore, "utf8")).toContain("node_modules/");
  await page.getByRole("button", { name: "Done" }).click();
  await expect(repairs(page).filter({ hasText: "gitignore" })).toHaveCount(0);

  // A real virtual environment.
  await repairs(page).filter({ hasText: "virtual environment" }).click();
  await page.getByRole("button", { name: /^Make this change/ }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Fixed and verified")).toBeVisible({ timeout: 30_000 });
  expect(existsSync(join(app.project("shop"), ".venv", "pyvenv.cfg"))).toBe(true);
  await page.getByRole("button", { name: "Done" }).click();

  // Report.
  await app.nav("Diagnostics").click();
  await page.getByRole("button", { name: "Export report" }).click();
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download" }).click()]);
  expect(download.suggestedFilename()).toMatch(/\.html$/);
  const report = readFileSync(await download.path(), "utf8");
  expect(report).toContain("<!doctype html>");
  expect(report).not.toContain("never-show-this");
  await expect(page.getByText("Report downloaded")).toBeVisible();

  // History, theme, restart.
  await app.nav("History").click();
  await expect(page.getByText(/Resolved: .*ignored by Git/)).toBeVisible();
  await app.nav("Settings").click();
  await page.getByText("Dark", { exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await app.restart();
  await expect(app.nav("Overview")).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await app.nav("History").click();
  await expect(page.getByText(/Resolved: .*ignored by Git/)).toBeVisible();
  await expect(page.getByRole("button", { name: /This computer/ }).last()).toBeVisible();
});

test("navigation: links, back, forward, refresh, unknown pages and during a scan", async ({ app, page }) => {
  await app.start({ delay: 0.06 });
  await app.skipIntroduction();
  for (const name of ["Environment", "Projects", "Diagnostics", "Fixes", "History", "Settings", "Explain an error"]) {
    await app.nav(name).click();
    await expect(app.nav(name)).toHaveAttribute("aria-current", "page");
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
    await expect(page).toHaveTitle(new RegExp(name));
  }
  await page.goBack();
  await expect(app.nav("Settings")).toHaveAttribute("aria-current", "page");
  await page.goForward();
  await expect(app.nav("Explain an error")).toHaveAttribute("aria-current", "page");
  await page.reload();
  await expect(app.nav("Explain an error")).toHaveAttribute("aria-current", "page");
  await go(page, "#/nonsense/%E0%A4%A");
  await expect(app.nav("Overview")).toHaveAttribute("aria-current", "page");
  await page.getByRole("banner").or(page.locator("body")).first().press("Escape");
  await page.getByRole("button", { name: "Scan", exact: true }).click();
  await expect(page.getByRole("progressbar")).toBeVisible();
  await app.nav("Settings").click();
  await expect(page.getByRole("button", { name: /Scanning/ })).toBeDisabled();
  await app.nav("Environment").click();
  await expect(page.getByText("Node.js", { exact: true })).toBeVisible({ timeout: 20_000 });
});

test("the introduction can be skipped, and doesn't come back", async ({ app, page }) => {
  await app.start();
  await app.skipIntroduction();
  await page.reload();
  await expect(app.nav("Overview")).toBeVisible();
  await app.restart();
  await expect(app.nav("Overview")).toBeVisible();
  await app.nav("Settings").click();
  await page.getByRole("button", { name: "Show the introduction again" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Find out why your code won't run");
});

test("a computer with no tools is reported as it is", async ({ app, page }) => {
  await app.start({ tools: "none" });
  await page.getByRole("button", { name: /^Check this/ }).click();
  await page.getByRole("button", { name: "See the results" }).click();
  await app.nav("Environment").click();
  await expect(page.getByRole("main")).toContainText("Not installed");
  await expect(page.getByRole("main").getByText("Installed", { exact: true })).toHaveCount(0);
});

test("each kind of project gets an accurate, understandable result", async ({ app, page }) => {
  await app.start();
  await app.skipIntroduction();
  const main = page.getByRole("main");
  const expected: [string, RegExp][] = [
    ["healthy-python", /No problems were found/],
    ["healthy node", /No problems were found|warning/],
    ["wrong-python", /<3\.9/],
    ["broken-config", /pyproject\.toml/],
    ["empty", /Not recognised|no project|recogni[sz]e/i],
    ["photos", /Not recognised|no project|recogni[sz]e/i],
    ["large", /too large/i],
    ["long-name", /xxx…/],
  ];
  for (const [name, text] of expected) {
    await app.addProject(name);
    await expect(main.getByText(/^Scanned/), name).toBeVisible();
    await expect(main, name).toContainText(text);
    await expect(main, name).not.toContainText("doesn't meet the requirement >=22");
  }
});

test("choosing a folder: cancel, no chooser, a file, and a folder that later disappears", async ({ app, page, problems }) => {
  await app.start();
  await app.skipIntroduction();
  await app.nav("Projects").click();
  await page.getByRole("button", { name: "Choose a project" }).click();
  const dialog = page.getByRole("dialog");
  app.answerFolderWindow("");
  await dialog.getByRole("button", { name: /^Choose a folder/ }).click();
  await expect(dialog.getByRole("button", { name: /^Choose a folder/ })).toBeEnabled();
  app.answerFolderWindow("unavailable");
  await dialog.getByRole("button", { name: /^Choose a folder/ }).click();
  await expect(dialog).toContainText("no folder chooser");
  await dialog.getByLabel("Or enter its path").fill(join(app.project("shop"), "app.py"));
  await page.keyboard.press("Enter");
  await expect(dialog).toContainText(/folder/);
  app.answerFolderWindow(app.project("photos"));
  await dialog.getByRole("button", { name: /^Choose a folder/ }).click();
  await expect(page.getByText(/^Scanned/)).toBeVisible();

  rmSync(app.project("photos"), { recursive: true });
  await page.getByRole("button", { name: "Diagnose", exact: true }).click();
  await expect(page.getByText(/doesn't exist|no longer/)).toBeVisible();
  problems.length = 0;
});

test("findings: filters, search and details work together", async ({ app, page }) => {
  await app.start();
  await app.withResults();
  await app.nav("Diagnostics").click();
  await expect(findings(page)).toHaveCount(5);
  await page.getByLabel("Category").selectOption({ label: "Node.js" });
  await page.getByLabel("Severity").selectOption({ label: "High" });
  for (const row of await findings(page).all()) await expect(row).toContainText("Node.js");
  await page.getByLabel("Search findings").fill("zzz");
  await expect(page.getByText("Nothing matches")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(findings(page)).toHaveCount(5);
  await page.getByText("Passed", { exact: true }).click();
  for (const row of await findings(page).all()) await expect(row.getByRole("img", { name: "Passed" })).toBeVisible();

  // Switching what's checked never leaves the old findings behind.
  await page.getByRole("button", { name: /^Checking/ }).click();
  await page.getByRole("menuitemradio", { name: "This computer" }).click();
  await expect(page.getByRole("main")).toContainText("This computer");
  await expect(page.getByRole("main")).not.toContainText("virtual environment");
});

test("a repair that fails, one that's out of date, and an undo", async ({ app, page, problems }) => {
  await app.start();
  await app.withResults();
  await app.nav("Fixes").click();
  await repairs(page).filter({ hasText: "gitignore" }).click();
  const ignore = join(app.project("shop"), ".gitignore");
  writeFileSync(ignore, "edited\n");
  await page.getByRole("button", { name: /^Make this change/ }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByRole("dialog", { name: "Nothing was changed" })).toContainText("changed after you saw the preview");
  await page.getByRole("button", { name: "Diagnose again" }).click();
  expect(readFileSync(ignore, "utf8")).toBe("edited\n");
  problems.length = 0; // The refusal is a 409.

  await expect(page.getByText("+node_modules/")).toBeVisible();
  await page.getByRole("button", { name: /^Make this change/ }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Fixed and verified")).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();
  await app.nav("History").click();
  await page.getByText("Repairs", { exact: true }).click();
  await page.getByRole("button", { name: "Undo" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Undo" }).click();
  await expect(page.getByText(/was restored/).first()).toBeVisible();
  expect(readFileSync(ignore, "utf8")).toBe("edited\n");

  // Python that can't create an environment.
  writeFileSync(join(app.root, "computer/bin/python3"), "#!/bin/sh\nexit 1\n");
  await app.nav("Fixes").click();
  await repairs(page).filter({ hasText: "virtual environment" }).click();
  await page.getByRole("button", { name: /^Make this change/ }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("The repair didn't work")).toBeVisible();
});

test("error explainer: known, unknown, long, repeated and cleared", async ({ app, page }) => {
  await app.start();
  await app.skipIntroduction();
  await app.nav("Explain an error").click();
  const input = page.getByLabel("Error message");
  const submit = page.getByRole("button", { name: "Explain", exact: true });
  await expect(submit).toBeDisabled();
  for (const [text, answer] of [
    ["ModuleNotFoundError: No module named 'requests'", "requests"],
    ["Error: Cannot find module 'express'", "express"],
    ["zsh: command not found: node", "node"],
  ] as const) {
    await input.fill(text);
    await submit.click();
    await expect(page.getByRole("article").first()).toContainText(answer);
  }
  await input.fill("the flux capacitor is misaligned");
  await submit.click();
  await expect(page.getByText(/won't guess/)).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(0);
  await input.fill(`${"x".repeat(150)}\n`.repeat(900) + "ModuleNotFoundError: No module named 'flask'");
  await submit.click();
  await expect(page.getByRole("article").first()).toContainText("flask");
  await input.fill("y".repeat(250_000));
  await submit.click();
  await expect(page.getByText(/only the last part/)).toBeVisible();
  await page.getByRole("button", { name: "Clear" }).click();
  await expect(input).toHaveValue("");
  await page.getByRole("button", { name: "Port already in use" }).click();
  await expect(page.getByRole("article").first()).toContainText("3000");
});

test("history: search, filter, open, export and delete", async ({ app, page }) => {
  await app.start();
  await app.withResults();
  await app.nav("History").click();
  await page.getByLabel("Kind of scan").selectOption({ label: "Projects" });
  await expect(page.getByRole("button", { name: /This computer/ })).toHaveCount(0);
  await page.getByLabel("Search projects and findings").fill("zzz");
  await expect(page.getByText("Nothing matches")).toBeVisible();
  await page.getByLabel("Search projects and findings").fill("shop");
  await page.getByRole("main").getByRole("button", { name: /shop/ }).last().click();
  await expect(findings(page).first()).toBeVisible();
  await page.getByRole("button", { name: "Export report" }).click();
  await page.getByText("Markdown", { exact: true }).click();
  await page.getByRole("button", { name: "Copy", exact: true }).click();
  await expect(page.getByText("Report copied")).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toMatch(/^# /);
  await page.getByRole("button", { name: "Delete this scan" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "History" })).toBeVisible();
  await page.getByLabel("Kind of scan").selectOption({ label: "Projects" });
  await expect(page.getByText("Nothing matches")).toBeVisible();
});

test("settings persist, and clearing history asks first", async ({ app, page }) => {
  await app.start();
  await app.withResults();
  await app.nav("Settings").click();
  const redact = page.getByRole("switch", { name: "Remove personal details from reports" });
  await redact.click();
  await page.getByLabel("Wait for each tool").selectOption({ label: "15 seconds" });
  for (const theme of ["Dark", "Light", "Dark", "Light"]) await page.getByText(theme, { exact: true }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.reload();
  await expect(redact).not.toBeChecked();
  await expect(page.getByLabel("Wait for each tool")).toHaveValue("15");
  await page.getByRole("button", { name: /^Clear history/ }).click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await app.nav("History").click();
  await expect(page.getByRole("main").getByRole("button", { name: /shop/ }).last()).toBeVisible();
  await app.nav("Settings").click();
  await page.getByRole("button", { name: /^Clear history/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Clear history" }).click();
  await expect(page.getByText(/^Deleted 2 scans/)).toBeVisible();
  await app.nav("History").click();
  await expect(page.getByText("No scans yet")).toBeVisible();
});

test("when the app is closed, the page says so and recovers", async ({ app, page, problems }) => {
  await app.start();
  await app.skipIntroduction();
  await app.stop();
  await page.getByRole("button", { name: "Scan", exact: true }).click();
  await expect(page.getByText(/isn't running|stopped|closed|connect/i)).toBeVisible();
  await expect(page.getByRole("button", { name: "Scan", exact: true })).toBeEnabled();
  problems.length = 0;
});

test("a repair that loses its connection never claims nothing happened", async ({ app, page, problems }) => {
  await app.start();
  await app.withResults();
  await app.nav("Fixes").click();
  await page.route("**/repairs/apply", (route) => route.abort());
  await repairs(page).filter({ hasText: "gitignore" }).click();
  await page.getByRole("button", { name: /^Make this change/ }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByRole("dialog", { name: "The result isn't known" })).toContainText("may have been made");
  problems.length = 0;
});

test("single-key shortcuts can be turned off, and search still works", async ({ app, page }) => {
  await app.start();
  await app.skipIntroduction();
  await page.keyboard.press("3");
  await expect(app.nav("Environment")).toHaveAttribute("aria-current", "page");
  await app.nav("Settings").click();
  await page.getByRole("switch", { name: "Single-key shortcuts" }).click();
  await expect(page.getByRole("switch", { name: "Single-key shortcuts" })).not.toBeChecked();
  await page.keyboard.press("3");
  await expect(app.nav("Settings")).toHaveAttribute("aria-current", "page");
  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByRole("dialog", { name: "Search" })).toBeVisible();
});

test("a repair can't be opened in the moment before a scan starts", async ({ app, page }) => {
  await app.start();
  await app.withResults();
  await app.nav("Fixes").click();
  await repairs(page).filter({ hasText: "gitignore" }).click();
  const change = page.getByRole("button", { name: /^Make this change/ });
  await expect(change).toBeEnabled();
  await page.route("**/api/scans", async (route) => {
    await new Promise((done) => setTimeout(done, 1_500));
    await route.continue();
  });
  await page.getByRole("button", { name: "Diagnose", exact: true }).click();
  await expect(change).toBeDisabled({ timeout: 1_000 });
  await expect(change).toBeEnabled({ timeout: 10_000 });
});
