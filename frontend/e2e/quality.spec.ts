import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "./app";

const views = ["overview", "projects", "environment", "diagnostics", "fixes", "history", "settings", "explain"];

async function open(page: Page, view: string) {
  await page.evaluate((to) => (location.hash = `#/${to}`), view);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForTimeout(250);
}

async function violations(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"])
    .analyze();
  return violations.map((v) => `${v.impact} ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 3).join(" | ")}`);
}

for (const colorScheme of ["light", "dark"] as const) {
  test(`every screen passes the accessibility checks, ${colorScheme}`, async ({ app, page }) => {
    test.setTimeout(90_000);
    await page.emulateMedia({ colorScheme });
    await app.start();
    await page.waitForTimeout(300);
    expect.soft(await violations(page), "introduction").toEqual([]);
    await app.withResults();
    for (const view of views) {
      await open(page, view);
      expect.soft(await violations(page), view).toEqual([]);
    }
    await open(page, "environment");
    await page.locator("summary").first().click();
    await page.waitForTimeout(300);
    expect.soft(await violations(page), "environment, open").toEqual([]);
    await open(page, "fixes");
    await page.getByRole("option", { name: /gitignore/ }).click();
    await page.getByRole("button", { name: /^Make this change/ }).click();
    await page.waitForTimeout(250);
    expect.soft(await violations(page), "approval").toEqual([]);
    await page.keyboard.press("Escape");
    await page.keyboard.press("ControlOrMeta+k");
    await page.waitForTimeout(250);
    expect.soft(await violations(page), "palette").toEqual([]);
    await page.keyboard.press("Escape");
    await open(page, "explain");
    await page.getByLabel("Error message").fill("ModuleNotFoundError: No module named 'requests'");
    await page.getByRole("button", { name: "Explain", exact: true }).click();
    await expect(page.getByRole("article")).toBeVisible();
    await page.waitForTimeout(300); // The hover colour has to finish fading in to be measured.
    expect.soft(await violations(page), "explanation").toEqual([]);
  });
}

const sizes = [
  [1920, 1080],
  [1440, 900],
  [1280, 800],
  [1024, 768],
  [768, 1024],
  [390, 844],
  [360, 800],
  [320, 640],
] as const;

test("nothing overflows or is cut off at any size", async ({ app, page }) => {
  test.setTimeout(90_000);
  await app.start();
  await app.withResults();
  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height });
    for (const view of views) {
      await open(page, view);
      const wide = await page.evaluate(() =>
        [document.documentElement, document.querySelector("main")].filter((e) => e && e.scrollWidth > e.clientWidth).length +
        [...document.querySelectorAll("main button, main a, main h1, main h2, main input, main select")].filter((e) => {
          const box = e.getBoundingClientRect();
          return box.width > 1 && (box.right > innerWidth + 1 || box.left < -1);
        }).length,
      );
      expect.soft(wide, `${view} at ${width}`).toBe(0);
    }
    await page.evaluate(() => (location.hash = "#/fixes"));
    await page.getByRole("option", { name: /gitignore/ }).click();
    await page.getByRole("button", { name: /^Make this change/ }).click();
    const box = await page.getByRole("dialog").boundingBox();
    expect.soft(box && box.x >= 0 && box.x + box.width <= width && box.y >= 0 && box.y + box.height <= height, `dialog at ${width}`).toBe(true);
    await page.keyboard.press("Escape");
  }
});

test("scan progress is visible on a small screen", async ({ app, page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await app.start({ delay: 0.06 });
  await page.getByRole("button", { name: "Skip" }).click();
  await page.getByRole("button", { name: "Scan", exact: true }).click();
  await expect(page.getByRole("progressbar")).toBeInViewport();
  await expect(page.getByRole("progressbar")).toHaveCount(0, { timeout: 20_000 });
});

test("a repair can be made with the keyboard alone, and focus returns", async ({ app, page }) => {
  await app.start();
  await app.withResults();
  const tabTo = async (name: RegExp) => {
    for (let i = 0; i < 60; i++) {
      await page.keyboard.press("Tab");
      const text = await page.evaluate(() => {
        const e = document.activeElement;
        return e?.getAttribute("aria-label") ?? e?.textContent ?? "";
      });
      if (name.test(text)) return;
    }
    throw new Error(`Couldn't reach ${name}`);
  };
  await tabTo(/^Fixes$/);
  const outline = await page.evaluate(() => getComputedStyle(document.activeElement as Element).outlineStyle);
  expect(outline).not.toBe("none");
  await page.keyboard.press("Enter");
  await tabTo(/Install Node/);
  for (let i = 0; i < 3; i++) await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("heading", { level: 2 })).toContainText("gitignore");
  await tabTo(/^Make this change/);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Make this change/ })).toBeFocused();
  await page.keyboard.press("Enter");
  await tabTo(/^Approve$/);
  await page.keyboard.press("Enter");
  await expect(page.getByText("Fixed and verified")).toBeVisible();

  // Moving through a list is one step for the Back button, not one per row.
  await page.keyboard.press("Escape");
  await page.goBack();
  await expect(app.nav("Fixes")).not.toHaveAttribute("aria-current", "page");
});

test("errors stay readable above an open dialog", async ({ app, page, problems }) => {
  await app.start();
  await app.withResults();
  await app.nav("Diagnostics").click();
  await page.getByRole("button", { name: "Export report" }).click();
  await page.route("**/report?*", (route) => route.fulfill({ status: 500, json: { message: "The report couldn't be created." } }));
  await page.getByRole("button", { name: "Download" }).click();
  await expect(page.getByRole("dialog").getByText("The report couldn't be created.")).toBeVisible();
  problems.length = 0;
});

test("reduced motion removes movement", async ({ app, page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await app.start();
  await app.skipIntroduction();
  await page.keyboard.press("ControlOrMeta+k");
  const duration = await page.getByRole("dialog").evaluate((e) => getComputedStyle(e).animationDuration);
  expect(Number.parseFloat(duration)).toBeLessThan(0.001);
});

test("it's quick, and never repeats itself", async ({ app, page }) => {
  await app.start();
  await app.withResults();
  const calls: string[] = [];
  page.on("request", (request) => request.url().includes("/api/") && calls.push(request.url()));
  for (const view of views) await open(page, view);
  await page.waitForTimeout(800);
  // Repairs, checks and history once each; nothing is polled while idle.
  expect(calls.length).toBeLessThanOrEqual(5);
  const start = Date.now();
  await page.evaluate(() => (location.hash = "#/diagnostics"));
  await expect(page.getByRole("heading", { level: 1, name: "Diagnostics" })).toBeVisible();
  expect(Date.now() - start).toBeLessThan(500);
});
