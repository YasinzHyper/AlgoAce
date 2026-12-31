import { type Request } from "@playwright/test"
import { attachScreenshots, expect, problemTitle, seededRoadmap, signIn, test } from "./fixtures"

// The API that playwright.config.ts starts, and that e2e/run.sh builds the client against.
const API_URL = "http://127.0.0.1:8000"

// A problem of the seeded first week whose page no other test opens.
const id = seededRoadmap.weeks[0].problems[1]

// The fields of the catalog's answer that this test compares with the page.
interface ProblemDetail {
  description: string
  acceptance_rate: number
  companies: string[]
}

// The page's request for its problem: GET /api/problems/catalog/<id>.
function isProblemRequest(url: URL) {
  return url.origin === API_URL && url.pathname.startsWith("/api/problems/catalog/")
}

test("the problem page shows its problem from the problem catalog", async ({ page }, testInfo) => {
  await signIn(page)

  // Opened by its address: the page asks the catalog for this one problem, with the session's
  // token.
  const problemRequest = page.waitForRequest(
    (req) => req.method() === "GET" && isProblemRequest(new URL(req.url())),
  )
  await page.goto(`/problems/${id}`)
  const request = await problemRequest
  expect(new URL(request.url()).pathname).toBe(`/api/problems/catalog/${id}`)
  expect(await request.headerValue("authorization")).toMatch(/^Bearer \S+$/)
  const response = await request.response()
  if (!response) {
    throw new Error("The problem request got no response")
  }
  expect(response.status()).toBe(200)
  const { problem }: { problem: ProblemDetail } = await response.json()

  // The page shows what the catalog answered: the title, the acceptance rate, the description's
  // first paragraph and every company.
  await expect(page.getByRole("heading", { level: 1, name: problemTitle(id) })).toBeVisible()
  await expect(page.getByText(`Acceptance ${problem.acceptance_rate}%`, { exact: true })).toBeVisible()
  const firstParagraph = problem.description.split(/\n{2,}/)[0].trim()
  await expect(page.getByText(firstParagraph, { exact: true })).toBeVisible()
  expect(problem.companies.length).toBeGreaterThan(0)
  const companies = page.getByRole("heading", { name: "Companies", exact: true }).locator("..")
  for (const company of problem.companies) {
    await expect(companies.getByText(company, { exact: true })).toBeVisible()
  }
  await expect(page.getByRole("link", { name: "View on LeetCode" })).toBeVisible()
  await attachScreenshots(page, testInfo, "problem-page")

  // The page no longer downloads the dataset file.
  const datasetRequests: string[] = []
  page.on("request", (req) => {
    if (new URL(req.url()).pathname.endsWith("/leetcode-problems-dataset.json")) {
      datasetRequests.push(req.url())
    }
  })
  await page.reload()
  await expect(page.getByRole("heading", { level: 1, name: problemTitle(id) })).toBeVisible()
  expect(datasetRequests).toEqual([])
})

test("the problem page shows its loading, error and not-found states", async ({ page }, testInfo) => {
  await signIn(page)

  // An id the catalog does not have: the API answers 404 and the page says so.
  const unknownRequest = page.waitForRequest((req) => isProblemRequest(new URL(req.url())))
  await page.goto("/problems/999999")
  expect((await (await unknownRequest).response())?.status()).toBe(404)
  await expect(page.getByRole("heading", { name: "Problem not found", exact: true })).toBeVisible()
  await expect(page.getByRole("link", { name: "Back to problems", exact: true })).toHaveAttribute(
    "href",
    "/problems",
  )
  await attachScreenshots(page, testInfo, "problem-not-found")

  // An id that is not a number is not found either, without asking the catalog.
  const asked: Request[] = []
  const recordProblemRequest = (req: Request) => {
    if (isProblemRequest(new URL(req.url()))) {
      asked.push(req)
    }
  }
  page.on("request", recordProblemRequest)
  await page.goto("/problems/not-a-number")
  await expect(page.getByRole("heading", { name: "Problem not found", exact: true })).toBeVisible()
  expect(asked).toEqual([])
  page.off("request", recordProblemRequest)

  // The catalog's answer is held back, then fails.
  let answer: () => void = () => {}
  const answered = new Promise<void>((resolve) => {
    answer = resolve
  })
  await page.route(isProblemRequest, async (route) => {
    await answered
    await route.fulfill({ status: 500, body: "Internal Server Error" })
  })
  await page.goto(`/problems/${id}`)
  await expect(page.getByRole("status", { name: "Loading the problem" })).toBeVisible()
  await expect(page.getByRole("heading", { name: "Problem not found", exact: true })).toHaveCount(0)
  await attachScreenshots(page, testInfo, "problem-loading")
  answer()
  await expect(page.getByRole("heading", { name: "Couldn't load this problem", exact: true })).toBeVisible()
  await expect(page.getByRole("heading", { name: "Problem not found", exact: true })).toHaveCount(0)
  await expect(page.getByRole("heading", { level: 1, name: problemTitle(id) })).toHaveCount(0)
  await attachScreenshots(page, testInfo, "problem-error")

  // Trying again reaches the API.
  await page.unroute(isProblemRequest)
  await page.getByRole("button", { name: "Try again", exact: true }).click()
  await expect(page.getByRole("heading", { level: 1, name: problemTitle(id) })).toBeVisible()
  await expect(page.getByRole("heading", { name: "Couldn't load this problem", exact: true })).toHaveCount(0)
})
