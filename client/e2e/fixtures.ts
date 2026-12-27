import { readFileSync } from "node:fs"
import path from "node:path"
import { test as base, type Page, type TestInfo } from "@playwright/test"
import seed from "./seed-data.json"

export { expect } from "@playwright/test"

// A week of the seeded roadmap: its topics (name to level), its problems' ids and the ids of
// those solved. (`Partial` because TypeScript gives each week of the JSON the other weeks'
// topic names as optional keys.)
interface SeededWeek {
  week: number
  DSA: Partial<Record<string, string>>
  Other: Partial<Record<string, string>>
  problems: number[]
  solved: number[]
}

// The test user and the roadmap that e2e/seed.mjs gives it, and the user the challenge test
// signs in as, which the seed gives no data. Throwaway values for a local database only.
export const testUser = seed.user
export const challengeUser = seed.challengeUser
export const seededRoadmap: Omit<typeof seed.roadmap, "weeks"> & { weeks: SeededWeek[] } = seed.roadmap

// A problem's title as the pages show it, from the dataset the client serves.
const dataset: { id: number; title: string }[] = JSON.parse(
  readFileSync(path.join(__dirname, "..", "public", "leetcode-problems-dataset.json"), "utf8"),
)
export function problemTitle(id: number): string {
  const problem = dataset.find((p) => p.id === id)
  if (!problem) {
    throw new Error(`Problem ${id} is not in the dataset`)
  }
  return problem.title
}

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1"])

// `test`, with a page that reaches the local client, API and Supabase only. Any other request
// (the avatar images on the home page, for one) is aborted, so the suite calls no external
// service and no production URL. (Playwright's examples name the second parameter `use`;
// `provide` keeps React's hook lint rule from taking it for a hook.)
export const test = base.extend({
  page: async ({ page }, provide) => {
    await page.route(
      (url) => url.protocol.startsWith("http") && !LOCAL_HOSTS.has(url.hostname),
      (route) => route.abort(),
    )
    await provide(page)
  },
})

// Signs a user in through the login page: the test user unless another is given. Signing in
// lands on the home page.
export async function signIn(page: Page, user: typeof testUser = testUser) {
  await page.goto("/login")
  await page.getByLabel("Email", { exact: true }).fill(user.email)
  await page.getByLabel("Password", { exact: true }).fill(user.password)
  await page.getByRole("button", { name: "Sign in" }).click()
  await page.waitForURL((url) => url.pathname === "/")
}

// The phone the suite checks layouts at: 390 px wide.
const PHONE_VIEWPORT = { width: 390, height: 844 }

// Attaches two full-page screenshots of the page as it is now to the report, `<name>-desktop`
// and `<name>-phone`, then puts the desktop viewport back. `animations: "disabled"` finishes
// CSS fade-ins and stops looping animations before each picture is taken. It cannot stop an
// animation run in JavaScript, such as a Recharts chart drawing itself (1.5 s, and again when
// the viewport changes size), so for a page with charts pass `settleMs` and each picture
// waits that long first. Nothing is asserted after that wait: it only lets the pictures show
// the finished charts.
export async function attachScreenshots(
  page: Page,
  testInfo: TestInfo,
  name: string,
  { settleMs = 0 }: { settleMs?: number } = {},
) {
  const desktopViewport = page.viewportSize()
  if (settleMs > 0) {
    await page.waitForTimeout(settleMs)
  }
  await testInfo.attach(`${name}-desktop`, {
    body: await page.screenshot({ fullPage: true, animations: "disabled" }),
    contentType: "image/png",
  })
  await page.setViewportSize(PHONE_VIEWPORT)
  // The sidebar switches to its phone layout through React state when the media query changes
  // (useIsMobile); give it two frames to render.
  await page.evaluate(
    () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  )
  if (settleMs > 0) {
    await page.waitForTimeout(settleMs)
  }
  await testInfo.attach(`${name}-phone`, {
    body: await page.screenshot({ fullPage: true, animations: "disabled" }),
    contentType: "image/png",
  })
  if (desktopViewport) {
    await page.setViewportSize(desktopViewport)
  }
}
