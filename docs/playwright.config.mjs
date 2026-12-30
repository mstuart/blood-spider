import { defineConfig } from "@playwright/test";

const host = "127.0.0.1";
const port = "4296";
const baseURL = `http://${host}:${port}`;

export default defineConfig({
  testDir: "./tests",
  use: {
    baseURL,
    browserName: "chromium",
    colorScheme: "light",
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
    viewport: { width: 1440, height: 960 },
  },
  webServer: {
    command: "node serve.mjs",
    env: { HOST: host, PORT: port },
    url: baseURL,
  },
});
