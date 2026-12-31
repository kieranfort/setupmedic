import { mkdirSync } from "node:fs";
import { expect, test } from "./app";

/** Not a test: `SHOTS=folder npx playwright test -c playwright.shots.config.ts` saves every screen. */
const folder = process.env.SHOTS ?? "e2e/results/shots";
mkdirSync(folder, { recursive: true });

const looks = [
  { name: "desktop-light", width: 1440, height: 900, theme: "light" },
  { name: "desktop-dark", width: 1440, height: 900, theme: "dark" },
  { name: "phone-light", width: 390, height: 844, theme: "light" },
] as const;

for (const { name, width, height, theme } of looks) {
  test(`every screen, ${name}`, async ({ app, page, problems }) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width, height });
    await page.emulateMedia({ colorScheme: theme });
    const shot = async (screen: string) => {
      await page.waitForTimeout(260);
      await page.screenshot({ path: `${folder}/${name}-${screen}.png` });
    };
    const go = async (hash: string) => {
      await page.evaluate((to) => (location.hash = to), hash);
      await page.waitForTimeout(120);
    };
    await app.start({ delay: 0.05 });
    await shot("01-onboarding");
    await page.getByRole("button", { name: /^Check this/ }).click();
    await shot("02-onboarding-scanning");
    await expect(page.getByRole("button", { name: "See the results" })).toBeVisible({ timeout: 20_000 });
    await shot("03-onboarding-results");
    await page.getByRole("button", { name: "See the results" }).click();
    await shot("04-overview-computer-only");
    await go("#/projects");
    await shot("05-projects-empty");
    await go("#/history");
    await shot("06-history");
    await go("#/projects");
    await page.getByRole("button", { name: "Choose a project" }).first().click();
    await page.getByLabel("Or enter its path").fill("/no/such/folder");
    await page.getByRole("button", { name: "Add", exact: true }).click();
    await expect(page.getByText(/exist|find/i).last()).toBeVisible();
    await shot("07-add-project-error");
    await page.getByLabel("Or enter its path").fill(app.project("shop"));
    await page.getByRole("button", { name: "Add", exact: true }).click();
    await shot("08-project-scanning");
    await expect(page.getByText(/^Scanned/)).toBeVisible({ timeout: 20_000 });
    await shot("09-project");
    await page.locator("main").evaluate((main) => main.scrollTo(0, main.scrollHeight));
    await shot("10-project-end");
    for (const [index, view] of ["overview", "environment", "diagnostics", "fixes", "projects", "settings", "explain"].entries()) {
      await go(`#/${view}`);
      await shot(`${11 + index}-${view}`);
    }
    await go("#/settings");
    await page.locator("main").evaluate((main) => main.scrollTo(0, main.scrollHeight));
    await shot("18-settings-end");
    await go("#/environment");
    await page.locator("summary").first().click();
    await shot("19-environment-open");
    await go("#/diagnostics");
    await page.getByRole("listbox", { name: "Findings" }).getByRole("option").first().click();
    await shot("20-finding");
    if (width > 700) {
      await page.getByLabel("Search findings").fill("zzzz");
      await shot("21-diagnostics-no-match");
      await page.getByRole("button", { name: "Export report" }).click();
      await shot("22-export");
      await page.keyboard.press("Escape");
      await page.keyboard.press("Control+k");
      await page.keyboard.press("Meta+k");
      await shot("23-palette");
      await page.keyboard.press("Escape");
    }
    await go("#/explain");
    await page.getByLabel("Error message").fill("Traceback (most recent call last):\n  File \"app.py\", line 1, in <module>\nModuleNotFoundError: No module named 'flask'");
    await page.getByRole("button", { name: "Explain", exact: true }).click();
    await shot("24-explained");
    await page.getByLabel("Error message").fill("zorp failed");
    await page.getByRole("button", { name: "Explain", exact: true }).click();
    await shot("25-not-recognised");
    await go("#/fixes");
    await page.getByRole("option", { name: /gitignore/ }).click();
    await shot("26-repair-plan");
    await page.getByRole("button", { name: /^Make this change/ }).click();
    await shot("27-repair-approve");
    await page.getByRole("button", { name: "Approve" }).click();
    await shot("28-repair-working");
    await expect(page.getByRole("button", { name: "Done" })).toBeVisible({ timeout: 20_000 });
    await shot("29-repair-done");
    await page.getByRole("button", { name: "Done" }).click();
    await go("#/history");
    await shot("30-history");
    if (width < 700) {
      await page.getByRole("button", { name: "Open navigation" }).click();
      await shot("31-navigation");
    }
    problems.length = 0;
  });
}
