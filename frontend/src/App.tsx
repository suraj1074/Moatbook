import { useCallback, useRef, useState } from 'react'
import { Panel, PanelGroup, PanelResizeHandle } from 'react-resizable-panels'
import type { ImperativePanelHandle } from 'react-resizable-panels'
import { api } from './api'
import { Explorer } from './components/Explorer'
import { useBackend } from './hooks/useBackend'
import { useGlobalEvents } from './hooks/useGlobalEvents'
import { useToasts } from './hooks/useToasts'
import { useWorkspace } from './hooks/useWorkspace'

export default function App() {
  const { toasts, toast } = useToasts()
  const reportError = useCallback((message: string) => toast(message, 'error'), [toast])
  const { stocks, activeStock, setActiveStock, refresh } = useWorkspace(reportError)
  const { dataStatus } = useBackend()
  const [openPath, setOpenPath] = useState<string | null>(null)
  const sidePanel = useRef<ImperativePanelHandle>(null)

  const toggleSide = () => {
    if (sidePanel.current?.isCollapsed()) sidePanel.current.expand()
    else sidePanel.current?.collapse()
  }

  useGlobalEvents({ onFocus: () => void refresh(), onToggleSide: toggleSide })

  const upload = async (dir: string, files: File[]) => {
    if (files.length === 0) return
    try {
      const res = await api.upload(dir, files)
      await refresh()
      if (res.saved.length) toast(`Added ${res.saved.length} file${res.saved.length > 1 ? 's' : ''} to ${dir}`)
      res.errors.forEach((e) => toast(`${e.name}: ${e.error}`, 'error'))
    } catch (e) {
      toast(`Upload failed: ${(e as Error).message}`, 'error')
    }
  }

  return (
    <div className="app">
      <PanelGroup direction="horizontal" autoSaveId="stock-layout-v1">
        <Panel ref={sidePanel} defaultSize={20} minSize={13} maxSize={35} order={1} collapsible collapsedSize={0}>
          <Explorer
            stocks={stocks}
            openPath={openPath}
            activeStock={activeStock}
            onOpenFile={setOpenPath}
            onSelectStock={setActiveStock}
            onRefresh={() => void refresh()}
            onUpload={upload}
            dataStatus={dataStatus}
            onCollapse={toggleSide}
          />
        </Panel>
        <PanelResizeHandle className="handle" />
        <Panel defaultSize={80} minSize={30} order={2}>
          <div className="side-empty">
            <p>{openPath ? <code>{openPath}</code> : 'Select a file'}<br />The viewer and the chat arrive in the next changes.</p>
          </div>
        </Panel>
      </PanelGroup>
      <div className="toasts">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>
        ))}
      </div>
    </div>
  )
}
