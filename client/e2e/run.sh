#!/usr/bin/env bash
# Runs the end-to-end suite in client/e2e against a throwaway local Supabase. See
# "End-to-end tests" in CONTRIBUTING.md. Needs Docker, the Supabase CLI, Node and the API's
# Python dependencies. Arguments are passed on to `playwright test`.
set -euo pipefail

client_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
repo_dir="$(dirname "$client_dir")"

# 1. A local Supabase, its schema built from supabase/migrations.
cd "$repo_dir"
if ! supabase status > /dev/null 2>&1; then
  supabase start
fi
status="$(supabase status -o env)"
status_value() {
  printf '%s\n' "$status" | sed -n "s/^$1=//p" | tr -d '"'
}
E2E_SUPABASE_URL="$(status_value API_URL)"
E2E_ANON_KEY="$(status_value ANON_KEY)"
E2E_SERVICE_ROLE_KEY="$(status_value SERVICE_ROLE_KEY)"
if [ -z "$E2E_SUPABASE_URL" ] || [ -z "$E2E_ANON_KEY" ] || [ -z "$E2E_SERVICE_ROLE_KEY" ]; then
  echo "supabase status did not report API_URL, ANON_KEY and SERVICE_ROLE_KEY" >&2
  exit 1
fi
export E2E_SUPABASE_URL E2E_ANON_KEY E2E_SERVICE_ROLE_KEY

# 2. The test user and its roadmap.
node "$client_dir/e2e/seed.mjs"

# 3. A production build of the client that talks to the local stack and the local API. These
# take precedence over anything in client/.env.local.
cd "$client_dir"
export NEXT_PUBLIC_SUPABASE_URL="$E2E_SUPABASE_URL"
export NEXT_PUBLIC_SUPABASE_ANON_KEY="$E2E_ANON_KEY"
export NEXT_PUBLIC_API_URL="http://127.0.0.1:8000"
export NEXT_PUBLIC_SITE_URL="http://localhost:3000"
npm run build

# 4. The tests. playwright.config.ts starts the API and the client, and stops them afterwards.
npx playwright test "$@"
