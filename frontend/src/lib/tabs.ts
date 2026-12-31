import type { OpenDoc, TreeNode } from '../types'
import { stockOf } from './paths'

export const MAX_TABS = 8
const STORAGE_KEY = 'openTabs.v1'

/** The open tabs of one company. `active` is the path of the tab being shown. */
export interface TabSet {
  tabs: OpenDoc[]
  active: string | null
}
/** Tabs are kept per company, keyed by the stock folder name ('' for a file outside any company). */
export type TabsByStock = Record<string, TabSet>
/** Where the reader had got to in a file, remembered while the tab is in the background. */
export interface ViewState {
  page?: number
  zoom?: number
  scroll?: number
  /** PDF: how far into `page` the reader was, as a fraction of the page height */
  offset?: number
}

export const tabKey = (path: string): string => stockOf(path) ?? ''
/** For each company, the symbols of its peers. */
export type PeerMap = Record<string, string[]>
/** The peers of each company, from the tree. */
export function peerMap(stocks: TreeNode[]): PeerMap {
  const out: PeerMap = {}
  for (const s of stocks) {
    const symbols = s.peer_symbols ?? s.peers?.map((p) => p.name) ?? []
    if (symbols.length) out[s.name] = symbols
  }
  return out
}
/**
 * The tab set a file opens in. A peer's file opens with the company being researched, so the chat stays where it is and
 * the peer's page sits beside it; any other file opens with its own company.
 */
export function homeOf(path: string, active: string | null, peers: PeerMap): string {
  const stock = stockOf(path)
  return stock && active && stock !== active && peers[active]?.includes(stock) ? active : tabKey(path)
}
const EMPTY: TabSet = { tabs: [], active: null }
export const setOf = (sets: TabsByStock, key: string | null): TabSet => sets[key ?? ''] ?? EMPTY

/** Put the remembered position into a tab so the viewer reopens it where it was left. */
function restore(tab: OpenDoc, view: ViewState | undefined, nonce: number, page?: number): OpenDoc {
  if (page !== undefined) return { ...tab, page, scroll: undefined, offset: undefined, zoom: view?.zoom ?? tab.zoom, nonce }
  return {
    ...tab,
    page: view?.page ?? tab.page,
    scroll: view?.scroll ?? tab.scroll,
    offset: view?.offset ?? tab.offset,
    zoom: view?.zoom ?? tab.zoom,
    nonce,
  }
}

export interface OpenResult {
  sets: TabsByStock
  /** paths closed to stay within MAX_TABS */
  evicted: string[]
}

/**
 * Open `path` as a tab. With focus the tab becomes the active one (a page citation also jumps to that page).
 * Without focus a new tab is added in the background, and an existing tab is left alone;
 * only a company with no active tab shows it.
 */
export function openTab(
  sets: TabsByStock,
  path: string,
  o: { page?: number; focus: boolean; nonce: number; view?: ViewState; key?: string },
): OpenResult {
  const key = o.key ?? tabKey(path)
  const set = setOf(sets, key)
  const existing = set.tabs.find((t) => t.path === path)
  let next: TabSet
  if (existing) {
    if (!o.focus || (set.active === path && o.page === undefined)) return { sets, evicted: [] }
    next = { tabs: set.tabs.map((t) => (t === existing ? restore(t, o.view, o.nonce, o.page) : t)), active: path }
  } else {
    const tab: OpenDoc = { path, page: o.page, nonce: o.nonce }
    next = { tabs: [...set.tabs, tab], active: o.focus || set.active === null ? path : set.active }
  }
  const evicted: string[] = []
  while (next.tabs.length > MAX_TABS) {
    const victim = next.tabs
      .filter((t) => t.path !== path && t.path !== next.active)
      .reduce((a, b) => (b.nonce < a.nonce ? b : a))
    evicted.push(victim.path)
    next = { ...next, tabs: next.tabs.filter((t) => t !== victim) }
  }
  return { sets: { ...sets, [key]: next }, evicted }
}

export function activateTab(sets: TabsByStock, key: string, path: string, nonce: number, view?: ViewState): TabsByStock {
  const set = setOf(sets, key)
  if (set.active === path) return sets
  const tab = set.tabs.find((t) => t.path === path)
  if (!tab) return sets
  return { ...sets, [key]: { tabs: set.tabs.map((t) => (t === tab ? restore(t, view, nonce) : t)), active: path } }
}

/** Close a tab. If it was the active one, the most recently used remaining tab takes over. */
export function closeTab(sets: TabsByStock, key: string, path: string, view?: (p: string) => ViewState | undefined, nonce = 0): TabsByStock {
  const set = setOf(sets, key)
  if (!set.tabs.some((t) => t.path === path)) return sets
  let tabs = set.tabs.filter((t) => t.path !== path)
  let active = set.active
  if (active === path) {
    const next = tabs.length ? tabs.reduce((a, b) => (b.nonce > a.nonce ? b : a)) : null
    active = next?.path ?? null
    if (next) tabs = tabs.map((t) => (t === next ? restore(t, view?.(t.path), nonce) : t))
  }
  return { ...sets, [key]: { tabs, active } }
}

/** Names for the tab strip: the file name, plus its folder when two open tabs share a name, and the peer's symbol for a peer's file. */
export function tabLabels(tabs: OpenDoc[], home?: string | null): Record<string, string> {
  const nameOf = (p: string) => p.split('/').pop() ?? p
  const counts: Record<string, number> = {}
  tabs.forEach((t) => (counts[nameOf(t.path)] = (counts[nameOf(t.path)] ?? 0) + 1))
  const out: Record<string, string> = {}
  for (const t of tabs) {
    const parts = t.path.split('/')
    const name = nameOf(t.path)
    const label = counts[name] > 1 && parts.length > 1 ? `${name} · ${parts[parts.length - 2]}` : name
    const stock = stockOf(t.path)
    out[t.path] = home && stock && stock !== home ? `${stock} · ${label}` : label
  }
  return out
}

export function saveTabs(sets: TabsByStock): void {
  const slim: Record<string, { paths: string[]; active: string | null }> = {}
  for (const [k, s] of Object.entries(sets)) if (s.tabs.length) slim[k] = { paths: s.tabs.map((t) => t.path), active: s.active }
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(slim))
  } catch {
    /* storage full or blocked: tabs just will not survive a reload */
  }
}

export function loadTabs(): TabsByStock {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}') as Record<string, { paths?: unknown; active?: unknown }>
    const out: TabsByStock = {}
    for (const [k, v] of Object.entries(raw)) {
      const paths = Array.isArray(v.paths) ? v.paths.filter((p): p is string => typeof p === 'string' && (tabKey(p) === k || (k !== '' && tabKey(p) !== ''))) : []
      const unique = [...new Set(paths)].slice(0, MAX_TABS)
      if (!unique.length) continue
      out[k] = {
        tabs: unique.map((path) => ({ path, nonce: 0 })),
        active: typeof v.active === 'string' && unique.includes(v.active) ? v.active : unique[0],
      }
    }
    return out
  } catch {
    return {}
  }
}
