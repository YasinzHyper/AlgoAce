import { type APIResponse } from "@playwright/test"
import { attachScreenshots, expect, signIn, test } from "./fixtures"

// The page gate in src/middleware.ts: a signed-out visitor is sent to /login from every page
// but /login, /signup and /auth/callback, and a signed-in one is sent from /login and /signup
// to the home page. Each case is checked twice: the server's answer to the request itself
// (`page.request` shares the page's cookies, and `maxRedirects: 0` keeps the redirect), and
// where the browser ends up.

// Pages behind the gate: the home page, the dashboard's pages and one page of each dynamic route.
const GATED_PAGES = [
  "/",
  "/dashboard",
  "/problems",
  "/problems/1",
  "/roadmap",
  "/roadmap/create",
  "/roadmap/1",
  "/analytics",
  "/practice/challenges",
  "/practice/challenges/1",
  "/profile",
  "/settings",
]

// The path a redirect answer sends the browser to.
function redirectPath(response: APIResponse) {
  return new URL(response.headers()["location"] ?? "", response.url()).pathname
}

test("a signed-out visitor is sent from the gated pages to the login page", async ({ page }, testInfo) => {
  for (const path of GATED_PAGES) {
    const response = await page.request.get(path, { maxRedirects: 0 })
    expect(response.status(), path).toBe(307)
    expect(redirectPath(response), path).toBe("/login")

    await page.goto(path)
    await expect(page, path).toHaveURL((url) => url.pathname === "/login")
  }
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible()
  await attachScreenshots(page, testInfo, "login")

  // The login and sign-up pages themselves are open.
  for (const path of ["/login", "/signup"]) {
    const response = await page.request.get(path, { maxRedirects: 0 })
    expect(response.status(), path).toBe(200)
  }
})

test("a signed-in visitor is sent from the login and sign-up pages to the home page", async ({ page }, testInfo) => {
  await signIn(page)

  for (const path of ["/login", "/signup"]) {
    const response = await page.request.get(path, { maxRedirects: 0 })
    expect(response.status(), path).toBe(307)
    expect(redirectPath(response), path).toBe("/")

    await page.goto(path)
    await expect(page, path).toHaveURL((url) => url.pathname === "/")
  }
  await attachScreenshots(page, testInfo, "home")

  // The gated pages open.
  for (const path of GATED_PAGES) {
    const response = await page.request.get(path, { maxRedirects: 0 })
    expect(response.status(), path).toBe(200)
  }
})
