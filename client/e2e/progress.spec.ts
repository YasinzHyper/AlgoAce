import { type Page } from "@playwright/test"
import { attachScreenshots, expect, problemTitle, seededRoadmap, signIn, test } from "./fixtures"

const week = seededRoadmap.weeks[0]
const total = seededRoadmap.weeks.reduce((sum, w) => sum + w.problems.length, 0)
const solved = seededRoadmap.weeks.reduce((sum, w) => sum + w.solved.length, 0)
// A problem of the first week that the seed leaves unsolved.
const [problemId] = week.problems.filter((id) => !week.solved.includes(id))

function completionCheckbox(page: Page) {
  return page
    .getByRole("link", { name: problemTitle(problemId), exact: true })
    .locator("..")
    .getByRole("checkbox", { name: "Mark as completed" })
}

// Ticks or unticks the problem's checkbox and waits until the API has saved it.
async function setCompleted(page: Page, completed: boolean) {
  const saved = page.waitForResponse(
    (response) => response.request().method() === "PUT" && response.url().includes("/api/progress/task/"),
  )
  if (completed) {
    await completionCheckbox(page).check()
  } else {
    await completionCheckbox(page).uncheck()
  }
  expect((await saved).ok()).toBe(true)
}

test("marking a problem complete moves the week's and the roadmap's progress", async ({ page }, testInfo) => {
  await signIn(page)

  await page.goto("/problems")
  await expect(page.getByText(`${week.solved.length}/${week.problems.length} done`)).toBeVisible()
  await expect(completionCheckbox(page)).not.toBeChecked()

  await setCompleted(page, true)
  await expect(completionCheckbox(page)).toBeChecked()
  await expect(page.getByText(`${week.solved.length + 1}/${week.problems.length} done`)).toBeVisible()
  await attachScreenshots(page, testInfo, "problem-marked-complete")

  // The roadmap list reads the progress back from the API.
  await page.goto("/roadmap")
  await expect(page.getByText(seededRoadmap.goal, { exact: true })).toBeVisible()
  await expect(page.getByText(`${solved + 1}/${total} problems`)).toBeVisible()
  await attachScreenshots(page, testInfo, "roadmap-after-marking")

  // Untick it again, so that the other tests find the data as the seed left it, and check that
  // the page shows the saved state after a reload.
  await page.goto("/problems")
  await expect(completionCheckbox(page)).toBeChecked()
  await setCompleted(page, false)
  await page.reload()
  await expect(page.getByText(`${week.solved.length}/${week.problems.length} done`)).toBeVisible()
  await expect(completionCheckbox(page)).not.toBeChecked()
})
