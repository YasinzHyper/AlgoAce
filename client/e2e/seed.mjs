// Puts the end-to-end test data into a local Supabase: the test user, created through the
// auth admin API, and one roadmap with a task and a progress row for each week, written the
// way the API writes them when it generates a roadmap (api/services/problem_service.py).
// Run by e2e/run.sh, which passes the local stack's URL and service-role key. It refuses any
// Supabase that is not on this machine.
import { readFileSync } from "node:fs"

const supabaseUrl = process.env.E2E_SUPABASE_URL
const serviceRoleKey = process.env.E2E_SERVICE_ROLE_KEY
if (!supabaseUrl || !serviceRoleKey) {
  throw new Error("E2E_SUPABASE_URL and E2E_SERVICE_ROLE_KEY must be set; run the suite with npm run test:e2e")
}
const { hostname } = new URL(supabaseUrl)
if (hostname !== "127.0.0.1" && hostname !== "localhost") {
  throw new Error(`Refusing to seed ${hostname}: the end-to-end data goes into a local Supabase only`)
}

const seed = JSON.parse(readFileSync(new URL("./seed-data.json", import.meta.url), "utf8"))

async function call(method, path, body) {
  const response = await fetch(`${supabaseUrl}${path}`, {
    method,
    headers: {
      apikey: serviceRoleKey,
      Authorization: `Bearer ${serviceRoleKey}`,
      "Content-Type": "application/json",
      Prefer: "return=representation",
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const text = await response.text()
  if (!response.ok) {
    throw new Error(`${method} ${path} failed with ${response.status}: ${text}`)
  }
  return text ? JSON.parse(text) : null
}

// Start without the test user, so that the script can run again on a stack that is still up.
// Deleting the user deletes its roadmaps, tasks and progress rows too (ON DELETE CASCADE).
const { users } = await call("GET", "/auth/v1/admin/users?per_page=1000")
for (const existing of users.filter((u) => u.email === seed.user.email)) {
  await call("DELETE", `/auth/v1/admin/users/${existing.id}`)
}

const user = await call("POST", "/auth/v1/admin/users", {
  email: seed.user.email,
  password: seed.user.password,
  email_confirm: true,
})

const plan = seed.roadmap
const deadline = new Date(Date.now() + plan.deadline_in_days * 24 * 60 * 60 * 1000)
const [roadmap] = await call("POST", "/rest/v1/roadmaps", {
  user_id: user.id,
  // The fields of the API's UserInput, as the roadmap form sends them.
  user_input: {
    goal: plan.goal,
    deadline: deadline.toISOString().slice(0, 10),
    weekly_hours: plan.weekly_hours,
    current_knowledge: plan.current_knowledge,
    weeks: plan.weeks.length,
  },
  roadmap_data: plan.weeks.map(({ week, DSA, Other }) => ({ week, DSA, Other })),
})

const tasks = await call(
  "POST",
  "/rest/v1/tasks",
  plan.weeks.map((w) => ({
    roadmap_id: roadmap.id,
    week: w.week,
    lc_problem_ids: w.problems,
    other_topics: Object.keys(w.Other),
  })),
)

await call(
  "POST",
  "/rest/v1/progress",
  tasks.map((task) => {
    const { problems, solved, Other } = plan.weeks.find((w) => w.week === task.week)
    return {
      roadmap_id: roadmap.id,
      task_id: task.id,
      user_id: user.id,
      completed: {
        problems: Object.fromEntries(problems.map((id) => [String(id), solved.includes(id)])),
        topics: Object.fromEntries(Object.keys(Other).map((topic) => [topic, false])),
      },
      completion_percentage: Math.trunc((solved.length / problems.length) * 100),
      total_problem_count: problems.length,
      completed_problem_count: solved.length,
    }
  }),
)

console.log(`Seeded the test user with roadmap ${roadmap.id}: ${tasks.length} weeks with a task and a progress row each`)
