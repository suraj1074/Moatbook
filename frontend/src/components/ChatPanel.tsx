import { AlertTriangle, PanelLeftOpen, Plus, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useChatList, isDraft } from '../hooks/useChatList'
import { useChatSend } from '../hooks/useChatSend'
import { useChatStore } from '../hooks/useChatStore'
import type { Chip, ModelInfo } from '../types'
import { Avatar } from './Avatar'
import { ChatMessages } from './ChatMessages'
import { ChatSwitcher } from './ChatSwitcher'
import { Composer } from './Composer'
import { EmptyChat } from './EmptyChat'

interface Props {
  stock: string | null
  openFile: string | null
  models: ModelInfo[]
  model: string
  onModel: (key: string) => void
  /** questions collected in the viewer, handed over to be sent as one message */
  batch: { n: number; chips: Chip[] } | null
  onBatchSent: () => void
  onBatchRejected: () => void
  sideCollapsed: boolean
  onExpandSide: () => void
  onCite: (path: string, page?: number) => void
  onFilesChanged: () => void
  onFileEdited: (path: string, open: boolean) => void
  autoSend: { stock: string; text: string } | null
  onAutoSent: () => void
  hasFirstLook: boolean
  onAddCompany: () => void
}

const CONTINUE_TEXT = 'Continue exactly where you stopped. Do not repeat anything you already wrote.'

export function ChatPanel({
  stock, openFile, models, model, onModel, batch, onBatchSent, onBatchRejected, sideCollapsed, onExpandSide, onCite,
  onFilesChanged, onFileEdited, autoSend, onAutoSent, hasFirstLook, onAddCompany,
}: Props) {
  const store = useChatStore()
  const chats = useChatList(stock, store)
  const send = useChatSend({ stock, openFile, model, store, chats, onFilesChanged, onFileEdited })
  const [input, setInput] = useState('')
  const inputRef = useRef<HTMLTextAreaElement>(null)

  const messages = store.messages.current[chats.activeId] ?? []
  const busy = store.busyIds.has(chats.activeId)
  const title = isDraft(chats.activeId) ? 'New chat' : (chats.list.find((c) => c.id === chats.activeId)?.title ?? 'Chat')

  const sendInput = () => void send(input, { onAccepted: () => setInput('') })
  const startNewChat = () => {
    chats.newChat()
    setInput('')
    inputRef.current?.focus()
  }

  // Start a queued command (the first-look run after adding a company) in a chat of its own.
  useEffect(() => {
    if (autoSend && autoSend.stock === stock) {
      onAutoSent()
      void send(autoSend.text, { newChat: true })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoSend, stock])

  // Questions collected while reading arrive here as one batch.
  useEffect(() => {
    if (!batch) return
    void send('', {
      chips: batch.chips,
      onAccepted: onBatchSent,
      onRefused: () => {
        chats.setNotice('The AI is still answering in this chat. Send your questions again when it finishes, or start a new chat.')
        onBatchRejected()
      },
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [batch])

  return (
    <div className="chat">
      <div className="panel-head">
        {sideCollapsed && (
          <button className="icon-btn" title="Show the sidebar (Ctrl/Cmd+B)" onClick={onExpandSide}>
            <PanelLeftOpen size={16} />
          </button>
        )}
        {stock && <Avatar symbol={stock} />}
        <span className="head-title">{stock ?? 'Chat'}</span>
        <ChatSwitcher
          chats={chats.list}
          activeId={chats.activeId}
          isDraft={isDraft(chats.activeId)}
          title={title}
          onSelect={(id) => void chats.select(id)}
          onNew={startNewChat}
          onRename={(id, name) => void chats.rename(id, name)}
          onDelete={(id) => void chats.remove(id)}
        />
        <span className="spacer" />
        <button className="icon-btn" title="New chat" onClick={startNewChat}>
          <Plus size={16} />
        </button>
      </div>
      {chats.notice && (
        <div className="notice-bar">
          <AlertTriangle size={13} /> {chats.notice}
          <button className="icon-btn" style={{ width: 22, height: 22 }} onClick={() => chats.setNotice(null)} title="Dismiss"><X size={12} /></button>
        </div>
      )}
      <ChatMessages
        messages={messages}
        busy={busy}
        onContinue={() => void send(CONTINUE_TEXT)}
        onCite={onCite}
        empty={
          <EmptyChat
            stock={stock}
            offerFirstLook={!hasFirstLook}
            onFirstLook={() => void send('/first-look', { newChat: messages.length > 0 })}
            onSuggest={(q) => {
              setInput(q)
              inputRef.current?.focus()
            }}
            onAddCompany={onAddCompany}
          />
        }
      />
      <Composer
        value={input}
        onChange={setInput}
        onSend={sendInput}
        onStop={() => store.aborts.current[chats.activeId]?.abort()}
        busy={busy}
        inputRef={inputRef}
        openFile={openFile}
        models={models}
        model={model}
        onModel={onModel}
      />
    </div>
  )
}
