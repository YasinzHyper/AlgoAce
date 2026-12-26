import { attachScreenshots, expect, problemTitle, seededRoadmap, signIn, test } from "./fixtures"

const total = seededRoadmap.weeks.reduce((sum, week) => sum + week.problems.length, 0)
const solved = seededRoadmap.weeks.reduce((sum, week) => sum + week.solved.length, 0)

test("the roadmap list leads to the roadmap's page and on to one of its weeks", async ({ page }, testInfo) => {
  await signIn(page)

  // The list: one card, with the seeded goal, length and progress.
  await page.goto("/roadmap")
  await expect(page.getByRole("heading", { level: 1, name: "Roadmaps" })).toBeVisible()
  await expect(page.getByText(seededRoadmap.goal, { exact: true })).toBeVisible()
  await expect(page.getByText(`${seededRoadmap.weeks.length} weeks`, { exact: true })).toBeVisible()
  await expect(page.getByText(`${solved}/${total} problems`)).toBeVisible()
  await attachScreenshots(page, testInfo, "roadmap-list")

  // The roadmap's page: its details, the progress panel and a node for each week's topics.
  await page.getByRole("link", { name: "View", exact: true }).click()
  await page.waitForURL(/\/roadmap\/\d+$/)
  await expect(page.getByRole("heading", { level: 1, name: seededRoadmap.goal })).toBeVisible()
  await expect(page.getByText(`Duration: ${seededRoadmap.weeks.length} weeks`, { exact: true })).toBeVisible()
  await expect(page.getByText("Progress vs plan", { exact: true })).toBeVisible()
  await expect(page.getByText(`${solved}/${total} problems`)).toBeVisible()
  for (const week of seededRoadmap.weeks) {
    const heading = page.getByRole("heading", { level: 3, name: `Week ${week.week}`, exact: true })
    await expect(heading).toBeVisible()
    const node = heading.locator("..")
    for (const topic of [...Object.keys(week.DSA), ...Object.keys(week.Other)]) {
      await expect(node.getByText(topic, { exact: true })).toBeVisible()
    }
  }
  await attachScreenshots(page, testInfo, "roadmap")

  // A week's link opens that week's problems.
  const week = seededRoadmap.weeks[1]
  await page.getByRole("link", { name: `Week ${week.week}`, exact: true }).click()
  await page.waitForURL((url) => url.pathname === "/problems" && url.searchParams.get("week") === String(week.week))
  await expect(page.getByText(`Week ${week.week}`, { exact: true })).toBeVisible()
  for (const id of week.problems) {
    await expect(page.getByRole("link", { name: problemTitle(id), exact: true })).toBeVisible()
  }
  await expect(page.getByText(`${week.solved.length}/${week.problems.length} done`)).toBeVisible()
  await attachScreenshots(page, testInfo, "roadmap-week")
})
