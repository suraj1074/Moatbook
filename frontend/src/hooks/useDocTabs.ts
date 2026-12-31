import { useCallback, useRef, useState } from 'react'
import { stockOf } from '../lib/paths'
import { MAX_TABS, activateTab, closeTab, loadTabs, openTab, saveTabs, setOf, tabKey } from '../lib/tabs'
import type { TabsByStock, ViewState } from '../lib/tabs'

interface Options {
  /** the company whose tabs are shown */
  activeStock: string | null
  /** opening a file makes its company the active one */
  onStock: (symbol: string) => void
  toast: (text: string) => void
}

/** The documents open for each company, which one is shown, and where the reader was in each. */
export function useDocTabs({ activeStock, onStock, toast }: Options) {
  const counter = useRef(0)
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
      const res = openTab(tabsRef.current, path, { page, focus: true, nonce: ++counter.current, view: views.current[path] })
      commit(res.sets)
      reportEvicted(res.evicted)
      const stock = stockOf(path)
      if (stock) onStock(stock)
    },
    [commit, reportEvicted, onStock],
  )

  /** add a file as a tab without taking the view away from what is being read */
  const openInBackground = useCallback(
    (path: string) => {
      const res = openTab(tabsRef.current, path, { focus: false, nonce: ++counter.current })
      commit(res.sets)
      reportEvicted(res.evicted)
    },
    [commit, reportEvicted],
  )

  const showTab = (path: string) => commit(activateTab(tabsRef.current, tabKey(path), path, ++counter.current, views.current[path]))

  const closeDocTab = (path: string) => {
    commit(closeTab(tabsRef.current, tabKey(path), path, (p) => views.current[p], ++counter.current))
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
