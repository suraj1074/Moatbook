import { useCallback, useRef } from 'react'
import { Panel, PanelGroup, PanelResizeHandle } from 'react-resizable-panels'
import type { ImperativePanelHandle } from 'react-resizable-panels'
import { api } from './api'
import { Explorer } from './components/Explorer'
import { Viewer } from './components/Viewer'
import { useBackend } from './hooks/useBackend'
import { useDocTabs } from './hooks/useDocTabs'
import { useGlobalEvents } from './hooks/useGlobalEvents'
import { useToasts } from './hooks/useToasts'
import { forgetPdf } from './hooks/usePdfDocument'
import { useWorkspace } from './hooks/useWorkspace'

export default function App() {
  const { toasts, toast } = useToasts()
  const reportError = useCallback((message: string) => toast(message, 'error'), [toast])
  const { stocks, activeStock, setActiveStock, refresh } = useWorkspace(reportError)
  const { dataStatus } = useBackend()
  const { tabs, doc, openFile, showTab, closeDocTab, rememberView } = useDocTabs({ activeStock, onStock: setActiveStock, toast })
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
      res.saved.forEach((path) => forgetPdf(api.rawUrl(path))) // a replaced PDF must be read again
      await refresh()
      if (res.saved.length) {
        toast(`Added ${res.saved.length} file${res.saved.length > 1 ? 's' : ''} to ${dir}`)
        openFile(res.saved[0])
      }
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
            openPath={doc?.path ?? null}
            activeStock={activeStock}
            onOpenFile={(p) => openFile(p)}
            onSelectStock={setActiveStock}
            onRefresh={() => void refresh()}
            onUpload={upload}
            dataStatus={dataStatus}
            onCollapse={toggleSide}
          />
        </Panel>
        <PanelResizeHandle className="handle" />
        <Panel defaultSize={80} minSize={30} order={2}>
          <Viewer doc={doc} tabs={tabs} onActivate={showTab} onCloseTab={closeDocTab} onView={rememberView} onCite={openFile} />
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
