import { attachScreenshots, expect, problemTitle, seededRoadmap, signIn, test } from "./fixtures"

const solvedIds = seededRoadmap.weeks.flatMap((week) => week.solved)

test("the analytics page shows the seeded solved problems", async ({ page }, testInfo) => {
  await signIn(page)

  await page.goto("/analytics")
  await expect(page.getByRole("heading", { level: 1, name: "Analytics" })).toBeVisible()

  // A stat card: its title, with the value and description beside it.
  const stat = (title: string) => page.getByText(title, { exact: true }).locator("..")
  await expect(stat("Problems Solved").getByText(String(solvedIds.length), { exact: true })).toBeVisible()
  // The seed's completions are from today, so the streak is one day long.
  await expect(stat("Current Streak").getByText("1 day", { exact: true })).toBeVisible()

  await expect(page.getByText("Progress Over Time", { exact: true })).toBeVisible()
  await expect(page.getByText("Recent Activity", { exact: true })).toBeVisible()
  for (const id of solvedIds) {
    await expect(page.getByRole("link", { name: problemTitle(id), exact: true })).toBeVisible()
  }
  // The progress chart draws itself in 1.5 s; let it finish before each picture.
  await attachScreenshots(page, testInfo, "analytics", { settleMs: 2_000 })
})
