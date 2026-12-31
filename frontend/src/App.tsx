import { useCallback, useEffect, useRef, useState } from 'react'
import { Panel, PanelGroup, PanelResizeHandle } from 'react-resizable-panels'
import type { ImperativePanelHandle } from 'react-resizable-panels'
import { api } from './api'
import { ChatPanel } from './components/ChatPanel'
import { Explorer } from './components/Explorer'
import { Viewer } from './components/Viewer'
import { useBackend } from './hooks/useBackend'
import { useDocTabs } from './hooks/useDocTabs'
import { useGlobalEvents } from './hooks/useGlobalEvents'
import { forgetPdf } from './hooks/usePdfDocument'
import { useToasts } from './hooks/useToasts'
import { useWorkspace } from './hooks/useWorkspace'
import type { TreeNode } from './types'

/** Does the company already have a first-look report? Then the chat does not offer to run one. */
function hasFirstLookReport(stocks: TreeNode[], stock: string | null): boolean {
  const walk = (n: TreeNode): boolean => (n.type === 'file' ? n.name.startsWith('first-look') : (n.children ?? []).some(walk))
  const node = stocks.find((s) => s.name === stock)
  return node ? walk(node) : false
}

export default function App() {
  const { toasts, toast } = useToasts()
  const reportError = useCallback((message: string) => toast(message, 'error'), [toast])
  const { stocks, activeStock, setActiveStock, refresh } = useWorkspace(reportError)
  const { models, model, setModel, dataStatus } = useBackend()
  const { tabs, doc, openFile, openInBackground, showTab, closeDocTab, rememberView } = useDocTabs({ activeStock, onStock: setActiveStock, toast })
  const [sideCollapsed, setSideCollapsed] = useState(false)
  const [wide, setWide] = useState(false)
  /** bumps when the AI changes a file, so the open document reloads */
  const [reloadKey, setReloadKey] = useState(0)
  const chatPanel = useRef<ImperativePanelHandle>(null)
  const sidePanel = useRef<ImperativePanelHandle>(null)

  const toggleSide = () => {
    if (sidePanel.current?.isCollapsed()) sidePanel.current.expand()
    else sidePanel.current?.collapse()
  }
  const toggleWide = () => {
    if (chatPanel.current?.isCollapsed()) chatPanel.current.expand()
    else chatPanel.current?.collapse()
  }

  useGlobalEvents({ onFocus: () => void refresh(), onToggleSide: toggleSide })

  // A saved layout must never leave the chat hidden with no way back.
  useEffect(() => {
    if (!doc && chatPanel.current?.isCollapsed()) chatPanel.current.expand()
  }, [doc])
  useEffect(() => {
    if (chatPanel.current?.isCollapsed()) chatPanel.current.expand()
  }, [])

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
        <Panel ref={sidePanel} defaultSize={20} minSize={13} maxSize={35} order={1} collapsible collapsedSize={0} onCollapse={() => setSideCollapsed(true)} onExpand={() => setSideCollapsed(false)}>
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
        <Panel ref={chatPanel} defaultSize={42} minSize={25} order={2} collapsible collapsedSize={0} onCollapse={() => setWide(true)} onExpand={() => setWide(false)}>
          <ChatPanel
            stock={activeStock}
            openFile={doc?.path ?? null}
            models={models}
            model={model}
            onModel={setModel}
            sideCollapsed={sideCollapsed}
            onExpandSide={toggleSide}
            onCite={openFile}
            onFilesChanged={() => void refresh()}
            onFileEdited={(path, open) => {
              void refresh()
              setReloadKey((k) => k + 1)
              if (open) openInBackground(path)
            }}
            hasFirstLook={hasFirstLookReport(stocks, activeStock)}
          />
        </Panel>
        <PanelResizeHandle className="handle" />
        <Panel defaultSize={38} minSize={20} order={3}>
          <Viewer doc={doc} tabs={tabs} onActivate={showTab} onCloseTab={closeDocTab} onView={rememberView} onCite={openFile} reloadKey={reloadKey} wide={wide} onToggleWide={toggleWide} />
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
