import { useState } from 'react'
import { api } from '../api'

interface Options {
  refresh: () => Promise<void>
  setActiveStock: (symbol: string) => void
  openFile: (path: string) => void
  toast: (text: string) => void
}

/** Adding a company: the dialog being open, creating the company, and the first-look run queued for the chat. */
export function useAddCompany({ refresh, setActiveStock, openFile, toast }: Options) {
  const [adding, setAdding] = useState(false)
  /** a command for the chat to run once the new company is active (the first look) */
  const [autoSend, setAutoSend] = useState<{ stock: string; text: string } | null>(null)

  const create = async (symbol: string, name: string | undefined, runFirstLook: boolean) => {
    const created = await api.createStock(symbol, name)
    await refresh()
    setActiveStock(created.symbol)
    openFile(created.thesis)
    if (runFirstLook) {
      setAutoSend({ stock: created.symbol, text: '/first-look' })
      toast(`Created ${created.symbol}. Running the first-look analysis in the chat.`)
    } else {
      toast(`Created ${created.symbol}. Type /first-look in the chat when you want the first analysis.`)
    }
  }

  return { adding, open: () => setAdding(true), close: () => setAdding(false), create, autoSend, clearAutoSend: () => setAutoSend(null) }
}
