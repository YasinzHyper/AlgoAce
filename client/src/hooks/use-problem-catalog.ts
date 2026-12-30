"use client"

import { useCallback, useEffect, useRef, useState } from "react"
import { supabase } from "@/utils/supabase/client"
import { API_BASE } from "@/utils/api"

/** A problem as `GET /api/problems/catalog` returns it. */
export interface CatalogProblem {
  id: number
  title: string
  difficulty: "Easy" | "Medium" | "Hard"
  acceptance_rate: number | null
  related_topics: string[]
  companies: string[]
  is_premium: boolean
  url: string | null
}

interface CatalogPage {
  problems: CatalogProblem[]
  total: number
  limit: number
  offset: number
}

/**
 * What narrows a set of problems: part of the title, a difficulty (`easy`, `medium` or
 * `hard`) and a topic name. An empty string leaves that filter out.
 */
export interface ProblemFilters {
  q: string
  difficulty: string
  topic: string
}

export interface ProblemSearchResult {
  /** The problems that pass the filters, in the order of the ids asked for. */
  problems: CatalogProblem[]
  /** How many problems pass the filters. */
  total: number
  /** How many of the ids asked for are problems in the catalog, before filtering. */
  unfilteredTotal: number
}

interface UseProblemSearchResult {
  data: ProblemSearchResult | null
  loading: boolean
  error: string | null
  refresh: () => void
}

const NO_FILTERS: ProblemFilters = { q: "", difficulty: "", topic: "" }

// The catalog route takes at most 100 ids a request, and returns at most 100 problems.
const MAX_IDS = 100

/** The longest title search (`q`) the catalog route takes; it refuses a longer one. */
export const MAX_QUERY_LENGTH = 100

function hasFilters(filters: ProblemFilters) {
  return Boolean(filters.q || filters.difficulty || filters.topic)
}

async function fetchCatalogPage(
  ids: number[],
  filters: ProblemFilters,
  limit: number,
  signal: AbortSignal
): Promise<CatalogPage> {
  const { data: sessionData } = await supabase.auth.getSession()
  if (!sessionData.session) throw new Error("Not authenticated")
  const token = sessionData.session.access_token

  const params = new URLSearchParams()
  for (const id of ids) params.append("ids", String(id))
  if (filters.q) params.set("q", filters.q)
  if (filters.difficulty) params.set("difficulty", filters.difficulty)
  if (filters.topic) params.set("topic", filters.topic)
  params.set("limit", String(limit))

  const res = await fetch(`${API_BASE}/api/problems/catalog?${params}`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  })
  if (!res.ok) {
    const body = await res.text()
    throw new Error(body || `Request failed with status ${res.status}`)
  }
  return res.json()
}

// The problems among `ids` that pass the filters, `MAX_IDS` ids a request, and how many there
// are. With `limit` at `MAX_IDS` every match comes back, since a request's matches never
// outnumber its ids; `total` counts them all whatever the limit.
async function searchByIds(
  ids: number[],
  filters: ProblemFilters,
  limit: number,
  signal: AbortSignal
): Promise<{ problems: CatalogProblem[]; total: number }> {
  const chunks: number[][] = []
  for (let i = 0; i < ids.length; i += MAX_IDS) chunks.push(ids.slice(i, i + MAX_IDS))
  const pages = await Promise.all(
    chunks.map((chunk) => fetchCatalogPage(chunk, filters, limit, signal))
  )
  return {
    problems: pages.flatMap((page) => page.problems),
    total: pages.reduce((sum, page) => sum + page.total, 0),
  }
}

/**
 * The problems with the given ids that pass `filters`, from `GET /api/problems/catalog`.
 *
 * `ids: null` waits (no request, `data` null): pass it while the ids are not known yet.
 * An empty list asks nothing and gives no problems. Ids that are not whole numbers are left
 * out, and each id counts once.
 *
 * While new filters load, `data` keeps the previous filters' results; when the ids change it
 * is null until their problems arrive. With filters set, one more request (once per set of
 * ids) counts the problems before filtering, for `unfilteredTotal`.
 */
export function useProblemSearch(
  ids: number[] | null,
  filters: ProblemFilters
): UseProblemSearchResult {
  const idsKey = ids === null ? null : ids.join(",")
  const q = filters.q.trim()
  const { difficulty, topic } = filters

  const [result, setResult] = useState<(ProblemSearchResult & { idsKey: string }) | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<{ idsKey: string; message: string } | null>(null)
  const [attempt, setAttempt] = useState(0)
  // How many problems each set of ids has before filtering. The catalog does not change
  // while the page is open, so a count is asked for once.
  const unfilteredTotals = useRef(new Map<string, number>())

  useEffect(() => {
    if (idsKey === null) {
      setResult(null)
      setLoading(false)
      setError(null)
      return
    }
    const wanted = Array.from(
      new Set(idsKey.split(",").filter(Boolean).map(Number).filter(Number.isSafeInteger))
    )
    if (wanted.length === 0) {
      setResult({ idsKey, problems: [], total: 0, unfilteredTotal: 0 })
      setLoading(false)
      setError(null)
      return
    }

    const current: ProblemFilters = { q, difficulty, topic }
    const filtered = hasFilters(current)
    const knownTotal = unfilteredTotals.current.get(idsKey)
    const controller = new AbortController()
    setLoading(true)
    setError(null)

    Promise.all([
      searchByIds(wanted, current, MAX_IDS, controller.signal),
      filtered && knownTotal === undefined
        ? searchByIds(wanted, NO_FILTERS, 1, controller.signal)
        : null,
    ])
      .then(([matches, all]) => {
        if (controller.signal.aborted) return
        const unfilteredTotal = filtered ? (all?.total ?? knownTotal ?? 0) : matches.total
        unfilteredTotals.current.set(idsKey, unfilteredTotal)
        setResult({ idsKey, problems: matches.problems, total: matches.total, unfilteredTotal })
      })
      .catch((e) => {
        if (controller.signal.aborted) return
        setResult(null)
        setError({ idsKey, message: e instanceof Error ? e.message : "Failed to load problems" })
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [idsKey, q, difficulty, topic, attempt])

  const refresh = useCallback(() => setAttempt((n) => n + 1), [])

  // What is returned belongs to the ids asked for now, not to ids asked for before.
  const data =
    result && result.idsKey === idsKey
      ? { problems: result.problems, total: result.total, unfilteredTotal: result.unfilteredTotal }
      : null
  const message = error && error.idsKey === idsKey ? error.message : null

  return { data, loading, error: message, refresh }
}
