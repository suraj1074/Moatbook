import { useCallback, useMemo, useState } from 'react'
import { Panel, PanelGroup, PanelResizeHandle } from 'react-resizable-panels'
import { api } from './api'
import { AddCompanyDialog } from './components/AddCompanyDialog'
import { ChatPanel } from './components/ChatPanel'
import { Explorer } from './components/Explorer'
import { Viewer } from './components/Viewer'
import { useAddCompany } from './hooks/useAddCompany'
import { useBackend } from './hooks/useBackend'
import { useDocTabs } from './hooks/useDocTabs'
import { useGlobalEvents } from './hooks/useGlobalEvents'
import { usePanels } from './hooks/usePanels'
import { useQuestionBatch } from './hooks/useQuestionBatch'
import { useToasts } from './hooks/useToasts'
import { forgetPdf } from './hooks/usePdfDocument'
import { useWorkspace } from './hooks/useWorkspace'
import { peerMap } from './lib/tabs'
import type { TreeNode } from './types'


/** Does the company already have a first-look report? Then the chat does not offer to run one. */
function hasFirstLookReport(stocks: TreeNode[], stock: string | null): boolean {
  const walk = (n: TreeNode): boolean => (n.type === 'file' ? n.name.startsWith('first-look') : (n.children ?? []).some(walk))
  const node = stocks.flatMap((s) => [s, ...(s.peers ?? [])]).find((s) => s.name === stock)
  return node ? walk(node) : false
}

export default function App() {
  const { toasts, toast } = useToasts()
  const reportError = useCallback((message: string) => toast(message, 'error'), [toast])
  const { stocks, activeStock, setActiveStock, refresh } = useWorkspace(reportError)
  const { models, model, setModel, dataStatus } = useBackend()
  const [reloadKey, setReloadKey] = useState(0)
  const peers = useMemo(() => peerMap(stocks), [stocks])
  const { tabs, doc, openFile, openInBackground, showTab, closeDocTab, rememberView } = useDocTabs({ activeStock, onStock: setActiveStock, peers, toast })
  const { sidePanel, chatPanel, sideCollapsed, setSideCollapsed, wide, setWide, toggleSide, toggleWide, showChat } = usePanels(doc !== null)
  const questions = useQuestionBatch(activeStock, showChat)

  const addCompany = useAddCompany({ refresh, setActiveStock, openFile, toast })
  useGlobalEvents({ onFocus: () => void refresh(), onAddCompany: addCompany.open, onToggleSide: toggleSide })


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

  const promote = async (symbol: string) => {
    try {
      await api.promoteStock(symbol)
      await refresh()
      toast(`${symbol} is now a company of its own`)
    } catch (e) {
      toast(`Could not promote ${symbol}: ${(e as Error).message}`, 'error')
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
            onAddCompany={addCompany.open}
            onUpload={upload}
            onPromote={(symbol) => void promote(symbol)}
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
            batch={questions.batch}
            onBatchSent={questions.sent}
            onBatchRejected={questions.rejected}
            sideCollapsed={sideCollapsed}
            onExpandSide={toggleSide}
            onCite={openFile}
            onFilesChanged={() => void refresh()}
            onFileEdited={(path, open) => {
              void refresh()
              setReloadKey((k) => k + 1)
              // The first edit of a reply (or a first-look report) gets a tab, without pulling you off the page you are reading.
              if (open) openInBackground(path)
            }}
            autoSend={addCompany.autoSend}
            onAutoSent={addCompany.clearAutoSend}
            hasFirstLook={hasFirstLookReport(stocks, activeStock)}
            onAddCompany={addCompany.open}
          />
        </Panel>
        <PanelResizeHandle className="handle" />
        <Panel defaultSize={38} minSize={20} order={3}>
          <Viewer
            doc={doc}
            tabs={tabs}
            home={activeStock}
            onActivate={showTab}
            onCloseTab={closeDocTab}
            onView={rememberView}
            wide={wide}
            onToggleWide={toggleWide}
            reloadKey={reloadKey}
            onCite={openFile}
            questions={questions.questions}
            onAddQuestion={questions.add}
            onRemoveQuestion={questions.remove}
            onSendQuestions={questions.send}
          />
        </Panel>
      </PanelGroup>

      {addCompany.adding && <AddCompanyDialog onClose={addCompany.close} onSubmit={addCompany.create} dataStatus={dataStatus} />}

      <div className="toasts">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>
        ))}
      </div>
    </div>
  )
}
