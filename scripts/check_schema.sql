-- Checks a local database built from supabase/migrations for what keeps users' rows private
-- in production: row-level security on every table with no policies, and every function in
-- public callable by the service role alone. CI runs it after supabase db reset:
--   psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -v ON_ERROR_STOP=1 -f scripts/check_schema.sql
DO $$
DECLARE
  -- A migration that adds a table adds its name here, in alphabetical order.
  expected text[] := ARRAY['challenges', 'interview_sessions', 'problem_completions', 'progress',
    'roadmap_feedback', 'roadmaps', 'tasks', 'topic_completions', 'user_streaks', 'users'];
  expected_functions text[] := ARRAY['get_leaderboard(text, integer)', 'refresh_user_streak(uuid)'];
  found text[];
  fn record;
  role_name text;
  function_count integer := 0;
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

  -- Every function in public that no extension owns, so that one a later migration adds is
  -- checked as well (Supabase's default privileges let anon and authenticated execute it).
  found := ARRAY[]::text[];
  FOR fn IN
    SELECT p.oid, p.proname::text || '(' || oidvectortypes(p.proargtypes) || ')' AS signature
    FROM pg_proc p
    WHERE p.pronamespace = 'public'::regnamespace
      AND NOT EXISTS (
        SELECT 1 FROM pg_depend d
        WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid AND d.deptype = 'e'
      )
    ORDER BY 2
  LOOP
    found := found || fn.signature;
    function_count := function_count + 1;
    IF NOT has_function_privilege('service_role', fn.oid, 'EXECUTE') THEN
      RAISE EXCEPTION 'service_role cannot execute public.%', fn.signature;
    END IF;
    FOREACH role_name IN ARRAY ARRAY['anon', 'authenticated'] LOOP
      IF has_function_privilege(role_name, fn.oid, 'EXECUTE') THEN
        RAISE EXCEPTION '% can execute public.%', role_name, fn.signature;
      END IF;
    END LOOP;
  END LOOP;
  IF NOT found @> expected_functions THEN
    RAISE EXCEPTION 'public functions are %, expected at least %', found, expected_functions;
  END IF;

  RAISE NOTICE 'schema checks passed: % tables, row-level security on, no policies, % functions for service_role only',
    array_length(expected, 1), function_count;
END $$;
