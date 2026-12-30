import { type Page, type Request } from "@playwright/test"
import { attachScreenshots, expect, problemTitle, seededRoadmap, signIn, test } from "./fixtures"

// The API that playwright.config.ts starts, and that e2e/run.sh builds the client against.
const API_URL = "http://127.0.0.1:8000"

const [week1, week2] = seededRoadmap.weeks

function isCatalogSearch(url: URL) {
  return url.origin === API_URL && url.pathname === "/api/problems/catalog"
}

// The request for a roadmap's tasks: GET /api/problems/<roadmap id>.
function isTasksRequest(url: URL) {
  return url.origin === API_URL && /^\/api\/problems\/\d+$/.test(url.pathname)
}

// The next catalog search the page sends whose query passes `matches`.
function nextCatalogSearch(page: Page, matches: (params: URLSearchParams) => boolean = () => true) {
  return page.waitForRequest((req) => {
    const url = new URL(req.url())
    return req.method() === "GET" && isCatalogSearch(url) && matches(url.searchParams)
  })
}

function params(request: Request) {
  return new URL(request.url()).searchParams
}

// Waits until the list shows the problems in `shown`, and none of the week's other problems.
async function expectProblems(page: Page, week: number[], shown: number[]) {
  for (const id of week) {
    const link = page.getByRole("link", { name: problemTitle(id), exact: true })
    if (shown.includes(id)) {
      await expect(link).toBeVisible()
    } else {
      await expect(link).toHaveCount(0)
    }
  }
}

function count(page: Page, shown: number, of: number) {
  return page.getByText(`${shown} of ${of}`, { exact: true })
}

// Picks `option` in the select that shows `current`. The difficulty and topic selects have no
// label (a combobox takes no name from its text), so each is found by the value it shows.
async function choose(page: Page, current: string, option: string) {
  await page.getByRole("combobox").filter({ hasText: new RegExp(`^${current}$`) }).click()
  await page.getByRole("option", { name: option, exact: true }).click()
}

test("the problems list searches and filters a week through the problem catalog", async ({ page }, testInfo) => {
  await signIn(page)

  // The week's problems come from the catalog, asked for by id with the session's token.
  const firstSearch = nextCatalogSearch(page)
  await page.goto("/problems")
  const first = await firstSearch
  expect(await first.headerValue("authorization")).toMatch(/^Bearer \S+$/)
  expect(params(first).getAll("ids")).toEqual(week1.problems.map(String))
  expect(params(first).has("q")).toBe(false)
  await expectProblems(page, week1.problems, week1.problems)
  await expect(count(page, week1.problems.length, week1.problems.length)).toBeVisible()

  // Searching by title.
  const search = page.getByPlaceholder("Search problems...")
  const titled = week1.problems.filter((id) => problemTitle(id).toLowerCase().includes("two"))
  expect(titled).toHaveLength(1)
  const searched = nextCatalogSearch(page, (p) => p.get("q") === "two")
  await search.fill("two")
  expect(params(await searched).getAll("ids")).toEqual(week1.problems.map(String))
  await expectProblems(page, week1.problems, titled)
  await expect(count(page, 1, week1.problems.length)).toBeVisible()
  await attachScreenshots(page, testInfo, "problems-search")

  // A search that matches none of the week's problems.
  await search.fill("no problem is called this")
  await expect(page.getByText("No problems match your filters", { exact: true })).toBeVisible()
  await expectProblems(page, week1.problems, [])
  await expect(count(page, 0, week1.problems.length)).toBeVisible()
  await attachScreenshots(page, testInfo, "problems-no-match")

  // The box stops at the 100 characters the catalog takes, so a longer search still finds
  // nothing instead of failing.
  const longSearch = "a search longer than any title ".repeat(5)
  const kept = longSearch.slice(0, 100)
  const longSearched = nextCatalogSearch(page, (p) => p.get("q") === kept)
  await search.fill(longSearch)
  await expect(search).toHaveValue(kept)
  expect((await (await longSearched).response())?.status()).toBe(200)
  await expect(page.getByText("No problems match your filters", { exact: true })).toBeVisible()
  await expect(page.getByText("Couldn't load this week's problems", { exact: true })).toHaveCount(0)
  await expect(count(page, 0, week1.problems.length)).toBeVisible()
  await search.fill("")
  await expectProblems(page, week1.problems, week1.problems)

  // Filtering by difficulty: the seeded first week has easy problems only.
  let filtered = nextCatalogSearch(page, (p) => p.get("difficulty") === "medium")
  await choose(page, "All difficulties", "Medium")
  await filtered
  await expect(page.getByText("No problems match your filters", { exact: true })).toBeVisible()
  await choose(page, "Medium", "Easy")
  await expectProblems(page, week1.problems, week1.problems)
  await expect(count(page, week1.problems.length, week1.problems.length)).toBeVisible()

  // And by topic, with the difficulty still set.
  filtered = nextCatalogSearch(page, (p) => p.get("topic") === "hash table" && p.get("difficulty") === "easy")
  await choose(page, "All topics", "Hash Table")
  await filtered
  // Two Sum (1) is the seeded first week's one problem with the topic Hash Table, and Longest
  // Substring Without Repeating Characters (3) the second week's.
  await expectProblems(page, week1.problems, [1])
  await expect(count(page, 1, week1.problems.length)).toBeVisible()

  // Another week keeps the filters: its one hash-table problem, of three.
  await choose(page, "Easy", "All difficulties")
  filtered = nextCatalogSearch(
    page,
    (p) => p.get("topic") === "hash table" && p.getAll("ids").join(",") === week2.problems.join(","),
  )
  await page.getByRole("link", { name: String(week2.week), exact: true }).click()
  await filtered
  await expect(page.getByText(`Week ${week2.week}`, { exact: true })).toBeVisible()
  await expectProblems(page, week2.problems, [3])
  await expect(count(page, 1, week2.problems.length)).toBeVisible()
  await attachScreenshots(page, testInfo, "problems-filtered")

  // The page no longer downloads the dataset file.
  const datasetRequests: string[] = []
  page.on("request", (req) => {
    if (new URL(req.url()).pathname.endsWith("/leetcode-problems-dataset.json")) {
      datasetRequests.push(req.url())
    }
  })
  await page.reload()
  await expectProblems(page, week2.problems, week2.problems)
  expect(datasetRequests).toEqual([])
})

test("the problems list shows its loading, error and empty states", async ({ page }, testInfo) => {
  await signIn(page)

  // The catalog's answer is held back, then fails.
  let answer: () => void = () => {}
  const answered = new Promise<void>((resolve) => {
    answer = resolve
  })
  await page.route(isCatalogSearch, async (route) => {
    await answered
    await route.fulfill({ status: 500, body: "Internal Server Error" })
  })
  await page.goto("/problems")
  await expect(page.getByRole("status", { name: "Loading this week's problems" })).toBeVisible()
  await expect(page.getByText("No problems match your filters", { exact: true })).toHaveCount(0)
  await attachScreenshots(page, testInfo, "problems-loading")
  answer()
  await expect(page.getByText("Couldn't load this week's problems", { exact: true })).toBeVisible()
  await expectProblems(page, week1.problems, [])
  await attachScreenshots(page, testInfo, "problems-error")

  // Trying again reaches the API.
  await page.unroute(isCatalogSearch)
  await page.getByRole("button", { name: "Try again", exact: true }).click()
  await expectProblems(page, week1.problems, week1.problems)
  await expect(page.getByText("Couldn't load this week's problems", { exact: true })).toHaveCount(0)

  // A week whose task has no problems says so, without asking the catalog.
  await page.route(isTasksRequest, async (route) => {
    const response = await route.fetch()
    const body: { tasks: { week: number; lc_problem_ids: number[] }[] } = await response.json()
    for (const task of body.tasks) {
      if (task.week === week1.week) {
        task.lc_problem_ids = []
      }
    }
    await route.fulfill({ response, json: body })
  })
  const searches: string[] = []
  page.on("request", (req) => {
    if (req.method() === "GET" && isCatalogSearch(new URL(req.url()))) {
      searches.push(req.url())
    }
  })
  await page.reload()
  await expect(page.getByText(`Week ${week1.week}`, { exact: true })).toBeVisible()
  await expect(page.getByText("No problems this week", { exact: true })).toBeVisible()
  await expect(page.getByText("No problems match your filters", { exact: true })).toHaveCount(0)
  await expectProblems(page, week1.problems, [])
  expect(searches).toEqual([])
  await attachScreenshots(page, testInfo, "problems-empty-week")
})
