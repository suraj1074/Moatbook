import { useEffect, useState } from 'react'
import { api } from '../api'
import { MIN_QUERY } from '../lib/company'
import type { Candidate } from '../lib/company'

/** Wait this long after the last keystroke before searching. */
const DEBOUNCE_MS = 280

/**
 * Search listed companies as the user types. A newer keystroke cancels the request still in flight.
 * `available` is false when the data service cannot be reached. With `enabled` off the search stays idle.
 */
export function useCompanySearch(query: string, enabled: boolean) {
  const [results, setResults] = useState<Candidate[]>([])
  const [searching, setSearching] = useState(false)
  const [available, setAvailable] = useState(true)

  useEffect(() => {
    const q = query.trim()
    if (!enabled || q.length < MIN_QUERY) {
      setResults([])
      setSearching(false)
      return
    }
    setSearching(true)
    const ctrl = new AbortController()
    const timer = setTimeout(() => {
      api
        .searchCompanies(q, ctrl.signal)
        .then((r) => {
          setAvailable(r.available)
          setResults(r.results)
          setSearching(false)
        })
        .catch((e: Error) => {
          if (e.name === 'AbortError') return
          setAvailable(false)
          setResults([])
          setSearching(false)
        })
    }, DEBOUNCE_MS)
    return () => {
      clearTimeout(timer)
      ctrl.abort()
    }
  }, [query, enabled])

  return { results, searching, available }
}
