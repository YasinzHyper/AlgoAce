import { type Page } from "@playwright/test"
import { attachScreenshots, challengeUser, expect, signIn, test } from "./fixtures"

// The parts of the API's replies that the test reads. A challenge's problems are drawn at
// random from the dataset, so the test takes them from the reply to the generate request.
interface Challenge {
  id: number
  title: string
  difficulty: string
  duration_minutes: number
  problems: { id: number; title: string; difficulty: string }[]
}
interface ChallengeResult {
  score: number
  base_points: number
  time_bonus: number
  solved: number
  total: number
}

// Waits for the API's answer to a request of the challenge routes, checks that it succeeded and
// returns its body.
async function apiReply<T>(page: Page, method: string, path: string, action: () => Promise<void>): Promise<T> {
  const reply = page.waitForResponse(
    (response) => response.request().method() === method && new URL(response.url()).pathname === path,
  )
  await action()
  const response = await reply
  expect(response.ok()).toBe(true)
  return (await response.json()) as T
}

test("a timed challenge runs from generating it through solving a problem to its result", async ({ page }, testInfo) => {
  // A user with no data of its own: completing the challenge records the solve, and the other
  // tests count the first user's solves.
  await signIn(page, challengeUser)

  await page.goto("/practice/challenges")
  await expect(page.getByRole("heading", { level: 1, name: "Coding Challenges" })).toBeVisible()
  await expect(page.getByText("No challenges yet", { exact: true })).toBeVisible()

  // Three easy problems, with the default length of 30 minutes.
  await page.getByRole("combobox", { name: "Difficulty", exact: true }).click()
  await page.getByRole("option", { name: "Easy", exact: true }).click()
  await page.getByRole("combobox", { name: "Problems", exact: true }).click()
  await page.getByRole("option", { name: "3 problems", exact: true }).click()
  await attachScreenshots(page, testInfo, "challenges")

  const { challenge } = await apiReply<{ challenge: Challenge }>(page, "POST", "/api/challenges/generate", () =>
    page.getByRole("button", { name: "Start challenge" }).click(),
  )
  expect(challenge).toMatchObject({ difficulty: "easy", duration_minutes: 30 })
  expect(challenge.problems).toHaveLength(3)
  for (const problem of challenge.problems) {
    expect(problem.difficulty).toBe("Easy")
  }

  // The session page: the timer runs and every problem can be ticked.
  await page.waitForURL((url) => url.pathname === `/practice/challenges/${challenge.id}`)
  await expect(page.getByRole("heading", { level: 1, name: challenge.title })).toBeVisible()
  await expect(page.getByText("Time remaining", { exact: true })).toBeVisible()
  await expect(page.getByText("0 of 3 solved", { exact: true })).toBeVisible()
  const checkbox = (title: string) => page.getByRole("checkbox", { name: `Mark ${title} as solved`, exact: true })
  for (const problem of challenge.problems) {
    await expect(checkbox(problem.title)).not.toBeChecked()
  }

  const [solved] = challenge.problems
  await apiReply(page, "PUT", `/api/challenges/${challenge.id}/solve`, () => checkbox(solved.title).check())
  await expect(checkbox(solved.title)).toBeChecked()
  await expect(page.getByText("1 of 3 solved", { exact: true })).toBeVisible()
  await attachScreenshots(page, testInfo, "challenge-in-progress")

  // Submitting scores it: 10 points for the easy problem, plus a bonus for the time left.
  const { result } = await apiReply<{ result: ChallengeResult }>(
    page,
    "POST",
    `/api/challenges/${challenge.id}/complete`,
    () => page.getByRole("button", { name: "Submit challenge" }).click(),
  )
  expect(result).toMatchObject({ solved: 1, total: 3, base_points: 10 })

  // The result replaces the timer, and the problems can no longer be ticked.
  await expect(page.getByText("Results", { exact: true })).toBeVisible()
  // A figure of the result card: its label, with the value beside it.
  const figure = (label: string) => page.getByText(label, { exact: true }).locator("..")
  await expect(figure("Total score").getByText(String(result.score), { exact: true })).toBeVisible()
  await expect(figure("Base points").getByText(String(result.base_points), { exact: true })).toBeVisible()
  await expect(figure("Solved").getByText("1/3", { exact: true })).toBeVisible()
  await expect(figure("Accuracy").getByText("33%", { exact: true })).toBeVisible()
  await expect(page.getByRole("checkbox")).toHaveCount(0)
  await attachScreenshots(page, testInfo, "challenge-result")

  // The challenge is listed with the past ones, with its score.
  await page.getByRole("link", { name: "All challenges" }).click()
  await page.waitForURL((url) => url.pathname === "/practice/challenges")
  const pastChallenge = page.getByRole("link").filter({ hasText: challenge.title })
  await expect(pastChallenge).toContainText("1/3 solved · 33%")
  await expect(pastChallenge).toContainText("completed")
  await expect(pastChallenge).toContainText(`${result.score}pts`)
})
