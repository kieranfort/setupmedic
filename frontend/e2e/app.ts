import { type ChildProcess, spawn } from "node:child_process";
import { mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { test as base, expect, type Page } from "@playwright/test";

const repository = resolve(import.meta.dirname, "../..");

interface Options {
  tools?: "normal" | "none";
  delay?: number;
}

/** The app running on a pretend computer. */
export class App {
  readonly root = realpathSync(mkdtempSync(join(tmpdir(), "medic-")));
  private process: ChildProcess | null = null;
  url = "";

  constructor(readonly page: Page) {}

  project = (name: string) => join(this.root, "code", name);
  answerFolderWindow = (answer: string) => writeFileSync(join(this.root, "picked"), answer);

  async start({ tools = "normal", delay = 0 }: Options = {}) {
    const child = spawn(
      "uv",
      ["run", "--quiet", "python", "-m", "tests.browser_server", this.root, "--tools", tools, "--delay", String(delay)],
      { cwd: repository, stdio: ["ignore", "pipe", "inherit"], detached: true },
    );
    this.process = child;
    if (!child.stdout) throw new Error("The server has no output");
    for await (const line of createInterface(child.stdout)) {
      if (line.startsWith("http")) {
        this.url = line;
        break;
      }
    }
    await this.page.goto(this.url);
  }

  async stop() {
    const child = this.process;
    this.process = null;
    if (!child?.pid || child.exitCode !== null) return;
    const exited = new Promise((done) => child.once("exit", done));
    process.kill(-child.pid, "SIGINT");
    await exited;
  }

  /** Closes and reopens the app, keeping its data. */
  async restart(options?: Options) {
    await this.stop();
    await this.start(options);
  }

  /** Past the introduction, with nothing scanned. */
  async skipIntroduction() {
    await this.page.getByRole("button", { name: "Skip" }).click();
    await expect(this.nav("Overview")).toBeVisible();
  }

  nav = (name: string) => this.page.getByRole("navigation", { name: "Main" }).getByRole("link", { name, exact: true });

  async addProject(name: string) {
    await this.page.evaluate(() => (location.hash = "#/projects"));
    await this.page.getByRole("button", { name: "Choose a project" }).first().click();
    await this.page.getByLabel("Or enter its path").fill(this.project(name));
    await this.page.getByRole("button", { name: "Add", exact: true }).click();
  }

  /** Past the introduction, with the computer and the broken project scanned. */
  async withResults() {
    await this.page.getByRole("button", { name: /^Check this/ }).click();
    await this.page.getByRole("button", { name: "See the results" }).click();
    await this.addProject("shop");
    await expect(this.page.getByText(/^Scanned/)).toBeVisible();
  }
}

export const test = base.extend<{ app: App; problems: string[] }>({
  // Any console error or failed request the test didn't expect fails it.
  problems: async ({ page }, use) => {
    const problems: string[] = [];
    page.on("console", (message) => {
      if (["error", "warning"].includes(message.type())) problems.push(message.text());
    });
    page.on("pageerror", (error) => problems.push(String(error)));
    await use(problems);
    expect(problems).toEqual([]);
  },
  app: async ({ page, problems: _ }, use) => {
    const app = new App(page);
    await use(app);
    await app.stop();
    rmSync(app.root, { recursive: true, force: true });
  },
});

export { expect };
