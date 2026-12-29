import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "e2e",
  use: { launchOptions: { executablePath: process.env.CHROMIUM_PATH } },
  expect: { timeout: 4000 },
});
