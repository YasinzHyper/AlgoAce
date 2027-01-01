import { type Page } from "@playwright/test"
import { challengeUser, expect, signIn, test, testUser } from "./fixtures"

// The API that playwright.config.ts starts, and that e2e/run.sh builds the client against.
const API_URL = "http://127.0.0.1:8000"

// A roadmap id that no row has.
const MISSING_ROADMAP_ID = 999_999_999

// Signs a user in and returns the Authorization header the client sends for them, taken from
// the problems list's request for the user's roadmaps.
async function authorizationFor(page: Page, user: typeof testUser) {
  await signIn(page, user)
  const roadmapRequest = page.waitForRequest(
    (req) => req.method() === "GET" && req.url().startsWith(`${API_URL}/api/roadmap`),
  )
  await page.goto("/problems")
  const authorization = await (await roadmapRequest).headerValue("authorization")
  expect(authorization).toMatch(/^Bearer /)
  return { Authorization: authorization ?? "" }
}

// POST /api/problems/recommend/{roadmap_id} replaces a roadmap's tasks, and no page calls it.
// This test sends it only requests it has to refuse: the test user's roadmap on behalf of the
// user the seed gives no data, and a roadmap that does not exist. Both are answered 404, and
// the test user's tasks are left as they were. It never asks for the test user's own roadmap.
test("the recommendation route refuses a roadmap that is not the caller's", async ({ page, request }) => {
  const owner = await authorizationFor(page, testUser)
  const roadmapsResponse = await request.get(`${API_URL}/api/roadmap/`, { headers: owner })
  expect(roadmapsResponse.status()).toBe(200)
  const { roadmaps }: { roadmaps: { id: number }[] } = await roadmapsResponse.json()
  expect(roadmaps.length).toBeGreaterThan(0)
  const roadmapId = roadmaps[0].id
  const tasksUrl = `${API_URL}/api/problems/${roadmapId}`
  const tasksBefore = await request.get(tasksUrl, { headers: owner })
  expect(tasksBefore.status()).toBe(200)

  // Signed out, then signed in as the other user. (Its token is valid, so a refusal of it
  // comes from the roadmap lookup: an invalid one would be answered 401.)
  await page.context().clearCookies()
  const otherUser = await authorizationFor(page, challengeUser)

  for (const id of [roadmapId, MISSING_ROADMAP_ID]) {
    const response = await request.post(`${API_URL}/api/problems/recommend/${id}`, { headers: otherUser })
    expect(response.status(), `roadmap ${id}`).toBe(404)
    expect(await response.json()).toEqual({ detail: "Roadmap not found" })
  }

  const tasksAfter = await request.get(tasksUrl, { headers: owner })
  expect(await tasksAfter.json()).toEqual(await tasksBefore.json())
})
