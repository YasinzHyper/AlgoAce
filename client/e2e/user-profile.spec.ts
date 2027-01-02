import { expect, seededRoadmap, signIn, test } from "./fixtures"

// The API that playwright.config.ts starts, and that e2e/run.sh builds the client against.
const API_URL = "http://127.0.0.1:8000"
const GET_PROFILE = `${API_URL}/api/user/`
const UPDATE_PROFILE = `${API_URL}/api/user/update`

// The profile routes take the caller from the Authorization header, like the other routers, and
// from nothing else. No page calls them, so this test calls them itself, with the token the
// signed-in client sends (taken from the problems list's request for the user's roadmaps). The
// seed gives the test user a profile row, and the test leaves it as it found it.
test("the profile routes take the token from the Authorization header only", async ({ page, request }) => {
  await signIn(page)
  const roadmapRequest = page.waitForRequest(
    (req) => req.method() === "GET" && req.url().startsWith(`${API_URL}/api/roadmap`),
  )
  await page.goto("/problems")
  const authorization = (await (await roadmapRequest).headerValue("authorization")) ?? ""
  expect(authorization).toMatch(/^Bearer /)
  const token = authorization.slice("Bearer ".length)
  const signedIn = { Authorization: authorization }

  const before = await request.get(GET_PROFILE, { headers: signedIn })
  expect(before.status()).toBe(200)
  const profile = await before.json()
  expect(profile.goal).toBe(seededRoadmap.goal)

  // A change that, were it accepted, would show in the row.
  const change = { deadline: profile.deadline, goal: "Changed by a refused request", weekly_hours: 1 }

  // The same valid token in the query string, with no header: the header is missing.
  expect((await request.get(GET_PROFILE, { params: { token } })).status()).toBe(422)
  expect((await request.post(UPDATE_PROFILE, { params: { token }, data: change })).status()).toBe(422)

  // A token the auth service rejects.
  const rejected = { Authorization: "Bearer not-a-token" }
  expect((await request.get(GET_PROFILE, { headers: rejected })).status()).toBe(401)
  expect((await request.post(UPDATE_PROFILE, { headers: rejected, data: change })).status()).toBe(401)

  const afterRefusals = await request.get(GET_PROFILE, { headers: signedIn })
  expect(await afterRefusals.json()).toEqual(profile)

  // With the header, an update goes through. It writes the values the row already has.
  const same = { deadline: profile.deadline, goal: profile.goal, weekly_hours: profile.weekly_hours }
  const update = await request.post(UPDATE_PROFILE, { headers: signedIn, data: same })
  expect(update.status()).toBe(200)
  expect(await update.json()).toEqual({ message: "User data updated successfully" })

  const afterUpdate = await request.get(GET_PROFILE, { headers: signedIn })
  expect(await afterUpdate.json()).toEqual(profile)
})
