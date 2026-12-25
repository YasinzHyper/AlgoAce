import { test as base } from "@playwright/test"
import seed from "./seed-data.json"

export { expect } from "@playwright/test"

// The test user and the roadmap that e2e/seed.mjs gives it. Throwaway values for a local
// database only.
export const testUser = seed.user
export const seededRoadmap = seed.roadmap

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
