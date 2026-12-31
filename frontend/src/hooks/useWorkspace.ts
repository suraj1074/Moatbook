import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import type { TreeNode } from '../types'

const ACTIVE_STOCK_KEY = 'activeStock'

/** The companies and their files, and which company is active. `onError` reports a backend that cannot be reached. */
export function useWorkspace(onError: (message: string) => void) {
  const [stocks, setStocks] = useState<TreeNode[]>([])
  const [activeStock, setActiveStock] = useState<string | null>(() => localStorage.getItem(ACTIVE_STOCK_KEY))

  const refresh = useCallback(async () => {
    try {
      setStocks((await api.tree()).stocks)
    } catch (e) {
      onError(`Cannot reach the backend: ${(e as Error).message}`)
    }
  }, [onError])

  useEffect(() => {
    void refresh()
  }, [refresh])

  useEffect(() => {
    if (activeStock) localStorage.setItem(ACTIVE_STOCK_KEY, activeStock)
  }, [activeStock])

  return { stocks, activeStock, setActiveStock, refresh }
}
