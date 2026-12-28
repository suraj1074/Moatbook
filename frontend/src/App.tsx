import { useCallback, useEffect, useRef, useState } from 'react'
import { Panel, PanelGroup, PanelResizeHandle } from 'react-resizable-panels'
import type { ImperativePanelHandle } from 'react-resizable-panels'
import { api } from './api'
import { AddCompanyDialog } from './components/AddCompanyDialog'
import { ChatPanel } from './components/ChatPanel'
import { Explorer } from './components/Explorer'
import { Viewer } from './components/Viewer'
import { stockOf } from './lib/lines'
import { MAX_TABS, activateTab, closeTab, loadTabs, openTab, saveTabs, setOf, tabKey } from './lib/tabs'
import type { TabsByStock, ViewState } from './lib/tabs'
import type { Chip, ModelInfo, TreeNode } from './types'

interface Toast {
  id: number
  kind: 'info' | 'error'
  text: string
}

const uid = () => Math.random().toString(36).slice(2, 10)

export default function App() {
  const [stocks, setStocks] = useState<TreeNode[]>([])
  const [activeStock, setActiveStock] = useState<string | null>(() => localStorage.getItem('activeStock'))
  /** passages with the user's questions, collected while reading, sent to the AI together */
  const [questions, setQuestions] = useState<Chip[]>([])
  const [batch, setBatch] = useState<{ n: number; chips: Chip[] } | null>(null)
  const [sideCollapsed, setSideCollapsed] = useState(false)
  const [models, setModels] = useState<ModelInfo[]>([])
  const [model, setModel] = useState<string>(() => localStorage.getItem('model') ?? '')
  const [toasts, setToasts] = useState<Toast[]>([])
  const [dataStatus, setDataStatus] = useState<string>('starting')
  const [reloadKey, setReloadKey] = useState(0)
  const [adding, setAdding] = useState(false)
  const [autoSend, setAutoSend] = useState<{ stock: string; text: string } | null>(null)
  const nonce = useRef(0)
  /** open documents, kept per company so each company has its own tabs */
  const [tabSets, setTabSets] = useState<TabsByStock>(loadTabs)
  const tabsRef = useRef(tabSets)
  /** where each open file was left (page, zoom, scroll); a ref because it changes on every scroll */
  const views = useRef<Record<string, ViewState>>({})
  const chatPanel = useRef<ImperativePanelHandle>(null)
  const sidePanel = useRef<ImperativePanelHandle>(null)
  const [wide, setWide] = useState(false)

  const toast = useCallback((text: string, kind: Toast['kind'] = 'info') => {
    const id = ++nonce.current
    setToasts((t) => [...t, { id, kind, text }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === 'error' ? 9000 : 5000)
  }, [])

  const refresh = useCallback(async () => {
    try {
      setStocks((await api.tree()).stocks)
    } catch (e) {
      toast(`Cannot reach the backend: ${(e as Error).message}`, 'error')
    }
  }, [toast])

  useEffect(() => {
    void refresh()
    api
      .models()
      .then((m) => {
        setModels(m.models)
        setModel((cur) => (m.models.some((x) => x.key === cur) ? cur : m.default))
      })
      .catch(() => undefined)
    // The data-tools server starts in the background; poll briefly until it is up.
    let tries = 0
    const poll = () =>
      api
        .health()
        .then((h) => {
          setDataStatus(h.data_tools)
          if (h.data_tools === 'starting' && ++tries < 10) setTimeout(poll, 2000)
        })
        .catch(() => setDataStatus('unavailable: backend not reachable'))
    poll()
    const onFocus = () => void refresh()
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setAdding(true)
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault()
        toggleSide()
      }
    }
    window.addEventListener('keydown', onKey)
    window.addEventListener('focus', onFocus)
    // Dropping a file outside a folder row must not make the browser navigate to it.
    const stop = (e: DragEvent) => e.preventDefault()
    window.addEventListener('dragover', stop)
    window.addEventListener('drop', stop)
    return () => {
      window.removeEventListener('focus', onFocus)
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('dragover', stop)
      window.removeEventListener('drop', stop)
    }
  }, [refresh])

  useEffect(() => {
    if (model) localStorage.setItem('model', model)
  }, [model])

  useEffect(() => {
    if (activeStock) localStorage.setItem('activeStock', activeStock)
    setQuestions([])
  }, [activeStock])

  const commitTabs = useCallback((next: TabsByStock) => {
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
      if (page !== undefined) views.current[path] = { ...views.current[path], page, scroll: undefined }
      const res = openTab(tabsRef.current, path, { page, focus: true, nonce: ++nonce.current, view: views.current[path] })
      commitTabs(res.sets)
      reportEvicted(res.evicted)
      const s = stockOf(path)
      if (s) setActiveStock(s)
    },
    [commitTabs, reportEvicted],
  )
  /** add a file as a tab without taking the view away from what is being read */
  const openInBackground = useCallback(
    (path: string) => {
      const res = openTab(tabsRef.current, path, { focus: false, nonce: ++nonce.current })
      commitTabs(res.sets)
      reportEvicted(res.evicted)
    },
    [commitTabs, reportEvicted],
  )
  const showTab = (path: string) => commitTabs(activateTab(tabsRef.current, tabKey(path), path, ++nonce.current, views.current[path]))
  const closeDocTab = (path: string) => {
    commitTabs(closeTab(tabsRef.current, tabKey(path), path, (p) => views.current[p], ++nonce.current))
    delete views.current[path]
  }
  const tabSet = setOf(tabSets, activeStock)
  const doc = tabSet.tabs.find((t) => t.path === tabSet.active) ?? null

  const createStock = async (symbol: string, name: string | undefined, runFirstLook: boolean) => {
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

  const hasFirstLook = (() => {
    const node = stocks.find((s) => s.name === activeStock)
    const walk = (n: TreeNode): boolean => n.type === 'file' ? n.name.startsWith('first-look') : (n.children ?? []).some(walk)
    return node ? walk(node) : false
  })()

  const upload = async (dir: string, files: File[]) => {
    if (files.length === 0) return
    try {
      const res = await api.upload(dir, files)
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

  const toggleSide = () => {
    if (sidePanel.current?.isCollapsed()) sidePanel.current.expand()
    else sidePanel.current?.collapse()
  }

  const toggleWide = () => {
    if (chatPanel.current?.isCollapsed()) chatPanel.current.expand()
    else chatPanel.current?.collapse()
  }

  // A saved layout must never leave the chat hidden with no way back.
  useEffect(() => {
    if (!doc && chatPanel.current?.isCollapsed()) chatPanel.current.expand()
  }, [doc])
  useEffect(() => {
    if (chatPanel.current?.isCollapsed()) chatPanel.current.expand()
  }, [])

  const addQuestion = (c: Omit<Chip, 'id'>) => setQuestions((prev) => [...prev, { ...c, id: uid() }])

  const sendQuestions = () => {
    if (questions.length === 0) return
    if (chatPanel.current?.isCollapsed()) chatPanel.current.expand()
    setBatch({ n: ++nonce.current, chips: questions })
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
            onAddCompany={() => setAdding(true)}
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
            batch={batch}
            onBatchSent={() => {
              setQuestions([])
              setBatch(null)
            }}
            onBatchRejected={() => setBatch(null)}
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
            autoSend={autoSend}
            onAutoSent={() => setAutoSend(null)}
            hasFirstLook={hasFirstLook}
            onAddCompany={() => setAdding(true)}
          />
        </Panel>
        <PanelResizeHandle className="handle" />
        <Panel defaultSize={38} minSize={20} order={3}>
          <Viewer
            doc={doc}
            tabs={tabSet.tabs}
            onActivate={showTab}
            onCloseTab={closeDocTab}
            onView={(path, patch) => {
              views.current[path] = { ...views.current[path], ...patch }
            }}
            wide={wide}
            onToggleWide={toggleWide}
            reloadKey={reloadKey}
            onCite={openFile}
            questions={questions}
            onAddQuestion={addQuestion}
            onRemoveQuestion={(id) => setQuestions((q) => q.filter((x) => x.id !== id))}
            onSendQuestions={sendQuestions}
          />
        </Panel>
      </PanelGroup>

      {adding && <AddCompanyDialog onClose={() => setAdding(false)} onSubmit={createStock} dataStatus={dataStatus} />}

      <div className="toasts">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>
        ))}
      </div>
    </div>
  )
}
