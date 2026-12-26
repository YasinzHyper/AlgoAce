import { attachScreenshots, expect, problemTitle, seededRoadmap, signIn, test } from "./fixtures"

test("the problems list shows the week's problems and opens one of them", async ({ page }, testInfo) => {
  await signIn(page)

  // The list opens on the first week of the only roadmap, with the solved problem ticked.
  const week = seededRoadmap.weeks[0]
  await page.goto("/problems")
  await expect(page.getByRole("heading", { level: 1, name: "Problems" })).toBeVisible()
  await expect(page.getByText(`Week ${week.week}`, { exact: true })).toBeVisible()
  await expect(page.getByText(`${week.solved.length}/${week.problems.length} done`)).toBeVisible()
  for (const id of week.problems) {
    const title = page.getByRole("link", { name: problemTitle(id), exact: true })
    await expect(title).toBeVisible()
    // The checkbox sits next to the title on each card.
    const checkbox = title.locator("..").getByRole("checkbox", { name: "Mark as completed" })
    if (week.solved.includes(id)) {
      await expect(checkbox).toBeChecked()
    } else {
      await expect(checkbox).not.toBeChecked()
    }
  }
  for (const topic of Object.keys(week.Other)) {
    await expect(page.getByText(topic, { exact: true })).toBeVisible()
  }
  await attachScreenshots(page, testInfo, "problems")

  // A problem's page, opened from its card. It knows the problem is solved. The page's AI
  // explanation and Get Help buttons are not pressed: they would call a model.
  const id = week.solved[0]
  await page.getByRole("link", { name: problemTitle(id), exact: true }).click()
  await page.waitForURL((url) => url.pathname === `/problems/${id}` && url.searchParams.has("task"))
  await expect(page.getByRole("heading", { level: 1, name: problemTitle(id) })).toBeVisible()
  await expect(page.getByText("Problem Description", { exact: true })).toBeVisible()
  await expect(page.getByRole("checkbox", { name: "Completed", exact: true })).toBeChecked()
  await attachScreenshots(page, testInfo, "problem")
})
