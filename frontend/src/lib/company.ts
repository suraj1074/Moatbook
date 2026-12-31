/** A company the user can pick in the add-company dialog. */
export interface Candidate {
  symbol: string
  name?: string
  /** the company already has a folder */
  added: boolean
  /** the symbol was typed in, not found by the search */
  manual?: boolean
}

/** An NSE symbol as the backend accepts it: letters, digits and & . _ -, up to 30 characters. */
const SYMBOL_OK = /^[A-Za-z0-9][A-Za-z0-9&._-]{0,29}$/

/** Shortest text that is searched for. */
export const MIN_QUERY = 2

/**
 * What the dialog lists: the search results, and below them what was typed as a symbol (so a company the search does
 * not find can still be added), unless the search is still running or already found that symbol.
 */
export function candidateRows(query: string, results: Candidate[], searching: boolean): Candidate[] {
  const typed = query.trim().toUpperCase()
  const manual = SYMBOL_OK.test(typed) && !results.some((r) => r.symbol === typed)
  return manual && !searching ? [...results, { symbol: typed, added: false, manual: true }] : results
}
