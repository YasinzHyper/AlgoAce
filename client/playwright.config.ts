import path from "node:path"
import { defineConfig, devices } from "@playwright/test"

// The end-to-end suite in e2e/. Run it with `npm run test:e2e` (e2e/run.sh), which starts a
// local Supabase, seeds it, builds the client and sets the E2E_* values read here. See
// "End-to-end tests" in CONTRIBUTING.md.
const supabaseUrl = process.env.E2E_SUPABASE_URL
const serviceRoleKey = process.env.E2E_SERVICE_ROLE_KEY
if (!supabaseUrl || !serviceRoleKey) {
  throw new Error("E2E_SUPABASE_URL and E2E_SERVICE_ROLE_KEY are not set; run the suite with npm run test:e2e")
}

// The client's address, and the API's. e2e/run.sh builds the client with this API address.
const clientUrl = "http://localhost:3000"
const apiPort = 8000

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  workers: 1,
  forbidOnly: !!process.env.CI,
  reporter: [["list"], ["html", { outputFolder: "playwright-report", open: "never" }]],
  expect: { timeout: 10_000 },
  use: {
    baseURL: clientUrl,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  projects: [{ name: "desktop", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `${process.env.E2E_PYTHON ?? "python"} -m uvicorn main:app --host 127.0.0.1 --port ${apiPort}`,
      cwd: path.join(__dirname, "..", "api"),
      url: `http://127.0.0.1:${apiPort}/health`,
      env: {
        SUPABASE_URL: supabaseUrl,
        // Row-level security is on for every table, so the API needs the service-role key,
        // as in production. This is the local stack's key.
        SUPABASE_KEY: serviceRoleKey,
        // No flow in the suite calls a model. A placeholder key means none could succeed.
        GEMINI_API_KEY: "e2e-placeholder",
        ALLOWED_ORIGINS: clientUrl,
      },
      stdout: "pipe",
      timeout: 120_000,
    },
    {
      // The production build that e2e/run.sh made.
      command: "npm run start -- --port 3000",
      url: `${clientUrl}/login`,
      timeout: 120_000,
    },
  ],
})
