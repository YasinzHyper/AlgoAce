import { expect, problemTitle, seededRoadmap, signIn, test } from "./fixtures"

// The API that playwright.config.ts starts, and that e2e/run.sh builds the client against.
const API_URL = "http://127.0.0.1:8000"
const CATALOG = `${API_URL}/api/problems/catalog`

interface ProblemSummary {
  id: number
  title: string
  difficulty: string
  related_topics: string[]
  companies: string[]
}

interface ProblemPage {
  problems: ProblemSummary[]
  total: number
  limit: number
  offset: number
}

function catalogUrl(params: [string, string | number][]) {
  const query = new URLSearchParams(params.map(([key, value]) => [key, String(value)]))
  return `${CATALOG}?${query}`
}

// The problems list uses the search route (problems-search.spec.ts) and a problem's page the
// single-problem route (problem-page.spec.ts). These tests call both routes directly, with the
// token the signed-in client sends, to check what they answer, and without a valid token.
test("the problem catalog searches and reads problems for a signed-in user", async ({ page, request }) => {
  await signIn(page)
  const roadmapRequest = page.waitForRequest(
    (req) => req.method() === "GET" && req.url().startsWith(`${API_URL}/api/roadmap`),
  )
  await page.goto("/problems")
  const authorization = await (await roadmapRequest).headerValue("authorization")
  expect(authorization).toMatch(/^Bearer /)
  const headers = { Authorization: authorization ?? "" }

  // A week's problems by id, in the week's order, with the titles the client's dataset has.
  const week = seededRoadmap.weeks[0]
  let response = await request.get(catalogUrl(week.problems.map((id) => ["ids", id])), { headers })
  expect(response.status()).toBe(200)
  let body: ProblemPage = await response.json()
  expect(body.problems.map((p) => p.id)).toEqual(week.problems)
  expect(body.problems.map((p) => p.title)).toEqual(week.problems.map(problemTitle))
  expect(body.total).toBe(week.problems.length)

  // Searching by title.
  response = await request.get(catalogUrl([["q", "two sum"]]), { headers })
  body = await response.json()
  expect(body.problems[0]).toMatchObject({ id: 1, title: problemTitle(1) })
  for (const problem of body.problems) {
    expect(problem.title.toLowerCase()).toContain("two sum")
  }

  // Filtering by difficulty and topic, one page at a time.
  response = await request.get(catalogUrl([["difficulty", "hard"], ["topic", "array"], ["limit", 5]]), { headers })
  body = await response.json()
  expect(body.problems).toHaveLength(5)
  expect(body.total).toBeGreaterThan(5)
  for (const problem of body.problems) {
    expect(problem.difficulty).toBe("Hard")
    expect(problem.related_topics).toContain("Array")
  }
  response = await request.get(
    catalogUrl([["difficulty", "hard"], ["topic", "array"], ["limit", 5], ["offset", 5]]),
    { headers },
  )
  const nextPage: ProblemPage = await response.json()
  expect(nextPage.total).toBe(body.total)
  expect(nextPage.problems[0].id).toBeGreaterThan(body.problems[4].id)

  // A search that matches nothing.
  response = await request.get(catalogUrl([["q", "no problem is called this"]]), { headers })
  expect(await response.json()).toEqual({ problems: [], total: 0, limit: 20, offset: 0 })

  // One problem, with its description, and one the dataset does not have.
  response = await request.get(`${CATALOG}/1`, { headers })
  expect(response.status()).toBe(200)
  const { problem } = await response.json()
  expect(problem.title).toBe(problemTitle(1))
  expect(problem.description).toContain("target")
  response = await request.get(`${CATALOG}/999999`, { headers })
  expect(response.status()).toBe(404)
})

test("the problem catalog refuses requests without a valid session", async ({ request }) => {
  for (const url of [CATALOG, `${CATALOG}/1`]) {
    expect((await request.get(url)).status()).toBe(422)
    const rejected = await request.get(url, { headers: { Authorization: "Bearer not-a-token" } })
    expect(rejected.status()).toBe(401)
  }
})
