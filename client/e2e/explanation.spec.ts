import { type Request } from "@playwright/test"
import { attachScreenshots, expect, problemTitle, seededRoadmap, signIn, test } from "./fixtures"

// The API that playwright.config.ts starts, and that e2e/run.sh builds the client against.
const API_URL = "http://127.0.0.1:8000"

// A reply in the shape the explanation route returns, with the kinds of line the panel turns
// into headings, list items and paragraphs, and text that looks like markup. The test answers
// the page's request itself, so the request never reaches the API and no model is called.
const markupLine = `Markup in a reply stays text: <img src=x onerror="window.explanationMarkupRan = true">`
const explanation = {
  problem_understanding: [
    "### Restating the problem",
    "Find the two numbers in the list that add up to the target.",
    "- The input is a List<Integer> and a target.",
    "1. Exactly one pair adds up to the target.",
  ].join("\n"),
  approaches: [
    {
      approach: [
        "### Hash map",
        "Keep a map from each number seen so far to its index.",
        "- Look up target - x before adding x.",
      ].join("\n"),
      time_complexity: "O(n) time",
      space_complexity: "O(n) space",
    },
  ],
  example_walkthrough: "Look up each number's complement in the map before adding the number.",
  edge_cases: ["- The same element cannot be used twice.", `- ${markupLine}`].join("\n"),
  tips: "- Describe the brute-force idea before improving on it.",
}

test("the explanation panel asks the API with the signed-in user's token", async ({ page }, testInfo) => {
  await signIn(page)

  // A problem's page, opened from its card so that it knows its task. It reads the task's
  // progress from the API with the session's token, which the explanation request must carry
  // as well.
  const id = seededRoadmap.weeks[0].problems[0]
  await page.goto("/problems")
  const progressRequest = page.waitForRequest(
    (req) => req.method() === "GET" && req.url().startsWith(`${API_URL}/api/progress/task/`),
  )
  await page.getByRole("link", { name: problemTitle(id), exact: true }).click()
  await page.waitForURL((url) => url.pathname === `/problems/${id}` && url.searchParams.has("task"))
  await expect(page.getByRole("heading", { level: 1, name: problemTitle(id) })).toBeVisible()
  const authorization = await (await progressRequest).headerValue("authorization")
  expect(authorization).toMatch(/^Bearer \S+$/)

  const explainRequests: Request[] = []
  await page.route(
    (url) => url.origin === API_URL && url.pathname === "/api/problems/explain",
    async (route) => {
      explainRequests.push(route.request())
      await route.fulfill({ json: { explanation } })
    },
  )

  await page.getByRole("tab", { name: "Explanation" }).click()
  await page.getByRole("button", { name: "Generate explanation" }).click()

  await expect(
    page.getByText("Find the two numbers in the list that add up to the target.", { exact: true }),
  ).toBeVisible()
  expect(explainRequests).toHaveLength(1)
  const [explainRequest] = explainRequests
  expect(explainRequest.method()).toBe("GET")
  expect(new URL(explainRequest.url()).searchParams.get("problem_id")).toBe(String(id))
  expect(await explainRequest.headerValue("authorization")).toBe(authorization)

  // The panel shows each part of the reply: a "###" line as a heading, "- " and numbered lines
  // as list items, other lines as paragraphs. The text is shown as written, angle brackets
  // included, and nothing in it becomes an element of the page.
  const [approach] = explanation.approaches
  for (const text of [
    "Keep a map from each number seen so far to its index.",
    approach.time_complexity,
    approach.space_complexity,
    explanation.example_walkthrough,
  ]) {
    await expect(page.getByText(text, { exact: true })).toBeVisible()
  }
  const panel = page.getByRole("tabpanel", { name: "Explanation" })
  await expect(panel.getByRole("heading", { level: 3, name: "Restating the problem", exact: true })).toBeVisible()
  await expect(panel.getByRole("heading", { level: 4, name: "Hash map", exact: true })).toBeVisible()
  await expect(panel.getByRole("listitem")).toHaveText([
    "The input is a List<Integer> and a target.",
    "1. Exactly one pair adds up to the target.",
    "Look up target - x before adding x.",
    "The same element cannot be used twice.",
    markupLine,
    "Describe the brute-force idea before improving on it.",
  ])
  await expect(panel.locator("img")).toHaveCount(0)
  await expect(page.getByRole("button", { name: "Generate explanation" })).toHaveCount(0)
  await attachScreenshots(page, testInfo, "problem-explanation")
})

// These requests do reach the API, which turns them away before it looks the problem up.
test("the explanation route refuses requests without a valid session", async ({ request }) => {
  const url = `${API_URL}/api/problems/explain?problem_id=${seededRoadmap.weeks[0].problems[0]}`
  expect((await request.get(url)).status()).toBe(422)
  const rejected = await request.get(url, { headers: { Authorization: "Bearer not-a-token" } })
  expect(rejected.status()).toBe(401)
})
