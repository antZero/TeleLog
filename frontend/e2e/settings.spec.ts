import { test as base, expect } from "@playwright/test";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { once } from "node:events";

const test = base.extend<{ demo: string }>({
  demo: async ({}, use) => {
    const server = spawn("uv", ["run", "python", "frontend/e2e/serve.py"], {
      cwd: "..",
      stdio: ["pipe", "pipe", "inherit"],
    });
    const exit = once(server, "exit");
    try {
      const lines = createInterface({ input: server.stdout });
      const url = await Promise.race([
        once(lines, "line").then(([url]) => url),
        exit.then(() => {
          throw Error("Demo exited");
        }),
      ]);
      await use(url);
    } finally {
      server.stdin.end();
      await exit;
    }
  },
});
test.beforeEach(async ({ page, demo }) => {
  page.on("pageerror", (e) => {
    throw e;
  });
  await page.goto(demo);
  await expect(page.locator("#save")).toBeEnabled();
});
test("persists preferences across tabs and renders real formats", async ({
  page,
}) => {
  const tab = (i: number) => page.locator("nav button").nth(i).click();
  await page.fill("#hide_delay", "17");
  await tab(1);
  await page.check("#split");
  await page.selectOption("#mode", "sql");
  await expect(page.locator("#preview")).toContainText("INSERT INTO logs");
  await page.selectOption("#mode", "template");
  await page.fill("#template", "sample {message}");
  await expect(page.locator("#preview")).toContainText("sample ");
  await tab(2);
  await page.fill("#key-split", "ctrl+y");
  await tab(4);
  await page.selectOption("#log_level", "DEBUG");
  await page.click("#save");
  await expect(page.locator("#status")).not.toHaveClass("error");
  await expect(page.locator("#save")).toBeEnabled();
  await page.reload();
  await expect(page.locator("#hide_delay")).toHaveValue("17");
  await tab(1);
  await expect(page.locator("#split")).toBeChecked();
  await tab(2);
  await expect(page.locator("#key-split")).toHaveValue("ctrl+y");
  await tab(4);
  await expect(page.locator("#log_level")).toHaveValue("DEBUG");
});
test("feeds synchronize sources and retain options on rename", async ({
  page,
}) => {
  await page.locator("nav button").nth(3).click();
  await page.selectOption("#feedChoice", "Morning Brief");
  await page.selectOption("#sourceView", "groups");
  await page.fill("#findChat", "studio");
  const items = page.locator("#sources input");
  await expect(items).toHaveCount(2);
  await items.first().uncheck();
  await expect(items.last()).not.toBeChecked();
  await page.check("#feedMediaDedup");
  await page.fill("#feedTitle", "New Brief");
  await page.click("#save");
  await expect(page.locator("#feedChoice")).toHaveValue("New Brief");
  await page.click("#reload");
  await page.selectOption("#feedChoice", "New Brief");
  await expect(page.locator("#feedMediaDedup")).toBeChecked();
  await expect(page.locator("#feedDedup")).toBeChecked();
  await expect(
    page.locator('input[value="demo:studio"]').first(),
  ).not.toBeChecked();
});
test("language switch and concurrent save conflict", async ({
  page,
  context,
  demo,
}) => {
  const other = await context.newPage();
  await other.goto(demo);
  await expect(other.locator("#save")).toBeEnabled();
  await page.selectOption("#language", "en");
  await page.click("#save");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await other.click("#save");
  await expect(other.locator("#status")).toHaveClass("error");
});

test("new feed, removal and log clearing stay within the demo", async ({
  page,
}) => {
  await page.locator("nav button").nth(3).click();
  await page.fill("#feedTitle", "Test feed");
  await page.locator("#sources input").first().check();
  await page.click("#save");
  await expect(page.locator("#feedChoice")).toHaveValue("Test feed");
  page.on("dialog", (d) => d.accept());
  await page.click("#deleteFeed");
  await expect(
    page.locator('#feedChoice option[value="Test feed"]'),
  ).toHaveCount(0);
  await page.locator("nav button").nth(4).click();
  const clear = page.waitForResponse((r) => r.request().method() === "DELETE");
  await page.click("#clearLogs");
  expect((await clear).status()).toBe(204);
});
