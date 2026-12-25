import { expect, seededRoadmap, test, testUser } from "./fixtures"

test("the test user signs in and sees the seeded roadmap on the dashboard", async ({ page }, testInfo) => {
  await page.goto("/login")
  await page.getByLabel("Email", { exact: true }).fill(testUser.email)
  await page.getByLabel("Password", { exact: true }).fill(testUser.password)
  await page.getByRole("button", { name: "Sign in" }).click()

  // Signing in lands on the home page.
  await page.waitForURL((url) => url.pathname === "/")

  await page.goto("/dashboard")
  await expect(page.getByText("Active roadmap", { exact: true })).toBeVisible()
  await expect(page.getByText(seededRoadmap.goal, { exact: true })).toBeVisible()
  const total = seededRoadmap.weeks.reduce((sum, week) => sum + week.problems.length, 0)
  const solved = seededRoadmap.weeks.reduce((sum, week) => sum + week.solved.length, 0)
  await expect(page.getByText(`${solved}/${total} problems`)).toBeVisible()

  // The stat cards fade in; `animations: "disabled"` finishes that before the picture is taken.
  await testInfo.attach("dashboard", {
    body: await page.screenshot({ fullPage: true, animations: "disabled" }),
    contentType: "image/png",
  })
})
