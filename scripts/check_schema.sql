-- Checks a local database built from supabase/migrations for what keeps users' rows private
-- in production: row-level security on every table with no policies, and the two functions
-- callable by the service role alone. CI runs it after supabase db reset:
--   psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -v ON_ERROR_STOP=1 -f scripts/check_schema.sql
DO $$
DECLARE
  expected text[] := ARRAY['challenges', 'interview_sessions', 'problem_completions', 'progress',
    'roadmap_feedback', 'roadmaps', 'tasks', 'topic_completions', 'user_streaks', 'users'];
  found text[];
  fn text;
  role_name text;
BEGIN
  SELECT array_agg(relname::text ORDER BY relname) INTO found
  FROM pg_class
  WHERE relnamespace = 'public'::regnamespace AND relkind IN ('r', 'p', 'v', 'm', 'f');
  IF found IS DISTINCT FROM expected THEN
    RAISE EXCEPTION 'public tables and views are %, expected %', found, expected;
  END IF;

  SELECT array_agg(relname::text ORDER BY relname) INTO found
  FROM pg_class
  WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' AND NOT relrowsecurity;
  IF found IS NOT NULL THEN
    RAISE EXCEPTION 'row-level security is off on %', found;
  END IF;

  SELECT array_agg(tablename::text || '.' || policyname::text) INTO found
  FROM pg_policies
  WHERE schemaname = 'public';
  IF found IS NOT NULL THEN
    RAISE EXCEPTION 'unexpected policies: %', found;
  END IF;

  FOREACH fn IN ARRAY ARRAY['public.refresh_user_streak(uuid)', 'public.get_leaderboard(text, integer)'] LOOP
    IF NOT has_function_privilege('service_role', fn, 'EXECUTE') THEN
      RAISE EXCEPTION 'service_role cannot execute %', fn;
    END IF;
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
      IF has_function_privilege(role_name, fn, 'EXECUTE') THEN
        RAISE EXCEPTION '% can execute %', role_name, fn;
      END IF;
    END LOOP;
  END LOOP;

  RAISE NOTICE 'schema checks passed: % tables, row-level security on, no policies, functions for service_role only',
    array_length(expected, 1);
END $$;
