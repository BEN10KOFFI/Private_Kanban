import { defineConfig, devices } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { execFileSync } from "node:child_process";
import { existsSync, unlinkSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const databasePath = join(tmpdir(), `pm-playwright-${randomUUID()}.sqlite3`);
const staticDirectory = resolve("out");
const backendPython = resolve(
  "../backend/.venv/Scripts/python.exe"
);
const pythonCommand = existsSync(backendPython)
  ? `"${backendPython}"`
  : "python";
const apiPort = Number(
  process.env.PM_E2E_PORT ??
    execFileSync(
      "python",
      [
        "-c",
        "import socket; s=socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1]); s.close()",
      ],
      { encoding: "utf8" }
    ).trim()
);
process.env.PM_E2E_PORT = String(apiPort);
const chromiumExecutablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;

process.once("exit", () => {
  for (const path of [databasePath, `${databasePath}-shm`, `${databasePath}-wal`]) {
    if (existsSync(path)) {
      unlinkSync(path);
    }
  }
});

export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  workers: 1,
  expect: {
    timeout: 10_000,
  },
  use: {
    baseURL: `http://127.0.0.1:${apiPort}`,
    trace: "retain-on-failure",
    ...(chromiumExecutablePath
      ? { launchOptions: { executablePath: chromiumExecutablePath } }
      : {}),
  },
  webServer: {
    command:
      `${pythonCommand} -m uvicorn app.main:app --app-dir ../backend --host 127.0.0.1 --port ${apiPort}`,
    url: `http://127.0.0.1:${apiPort}/api/health`,
    reuseExistingServer: false,
    timeout: 120_000,
    env: {
      PM_DATABASE_PATH: databasePath,
      PM_STATIC_DIR: staticDirectory,
    },
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
