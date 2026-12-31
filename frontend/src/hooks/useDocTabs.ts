import { useCallback, useRef, useState } from 'react'
import { MAX_TABS, activateTab, closeTab, homeOf, loadTabs, openTab, saveTabs, setOf } from '../lib/tabs'
import type { PeerMap, TabsByStock, ViewState } from '../lib/tabs'

interface Options {
  /** the company whose tabs are shown */
  activeStock: string | null
  /** opening a file makes its company the active one (a peer's file keeps the company being researched) */
  onStock: (symbol: string) => void
  /** the peers of each company: their files open with the company, not in a tab set of their own */
  peers: PeerMap
  toast: (text: string) => void
}

/** The documents open for each company, which one is shown, and where the reader was in each. */
export function useDocTabs({ activeStock, onStock, peers, toast }: Options) {
  const counter = useRef(0)
  // read when a file is opened, so opening does not change identity with every company switch
  const where = useRef({ activeStock, peers })
  where.current = { activeStock, peers }
  const [tabSets, setTabSets] = useState<TabsByStock>(loadTabs)
  const tabsRef = useRef(tabSets)
  /** where each open file was left (page and how far into it, zoom, scroll); a ref because it changes on every scroll */
  const views = useRef<Record<string, ViewState>>({})

  const commit = useCallback((next: TabsByStock) => {
    if (next === tabsRef.current) return
    tabsRef.current = next
    setTabSets(next)
    saveTabs(next)
  }, [])

  const reportEvicted = useCallback(
    (paths: string[]) => {
      if (paths.length) toast(`Closed ${paths.map((p) => p.split('/').pop()).join(', ')} to stay within ${MAX_TABS} tabs`)
    },
    [toast],
  )

  /** open a file in its company's tab strip and show it (a page jumps there) */
  const openFile = useCallback(
    (path: string, page?: number) => {
      if (page !== undefined) views.current[path] = { ...views.current[path], page, scroll: undefined, offset: undefined }
      const key = homeOf(path, where.current.activeStock, where.current.peers)
      const res = openTab(tabsRef.current, path, { page, focus: true, nonce: ++counter.current, view: views.current[path], key })
      commit(res.sets)
      reportEvicted(res.evicted)
      if (key) onStock(key)
    },
    [commit, reportEvicted, onStock],
  )

  /** add a file as a tab without taking the view away from what is being read */
  const openInBackground = useCallback(
    (path: string) => {
      const key = homeOf(path, where.current.activeStock, where.current.peers)
      const res = openTab(tabsRef.current, path, { focus: false, nonce: ++counter.current, key })
      commit(res.sets)
      reportEvicted(res.evicted)
    },
    [commit, reportEvicted],
  )

  // the strip shows the active company's tabs, so a tab being shown or closed is in that set
  const showTab = (path: string) => commit(activateTab(tabsRef.current, activeStock ?? '', path, ++counter.current, views.current[path]))

  const closeDocTab = (path: string) => {
    commit(closeTab(tabsRef.current, activeStock ?? '', path, (p) => views.current[p], ++counter.current))
    delete views.current[path]
  }

  /** remember where the reader got to in a file */
  const rememberView = (path: string, patch: ViewState) => {
    views.current[path] = { ...views.current[path], ...patch }
  }

  const { tabs, active } = setOf(tabSets, activeStock)
  const doc = tabs.find((t) => t.path === active) ?? null
  return { tabs, doc, openFile, openInBackground, showTab, closeDocTab, rememberView }
}
