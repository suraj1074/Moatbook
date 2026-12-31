import { useEffect, useRef, useState } from 'react'
import type { ImperativePanelHandle } from 'react-resizable-panels'

/** The sidebar and the chat can each be hidden. This keeps their handles and whether they are hidden. */
export function usePanels(hasDocument: boolean) {
  const sidePanel = useRef<ImperativePanelHandle>(null)
  const chatPanel = useRef<ImperativePanelHandle>(null)
  const [sideCollapsed, setSideCollapsed] = useState(false)
  /** the chat is hidden to give the document the whole width */
  const [wide, setWide] = useState(false)

  const toggle = (panel: ImperativePanelHandle | null) => (panel?.isCollapsed() ? panel.expand() : panel?.collapse())
  const toggleSide = () => toggle(sidePanel.current)
  const toggleWide = () => toggle(chatPanel.current)
  const showChat = () => {
    if (chatPanel.current?.isCollapsed()) chatPanel.current.expand()
  }

  // A saved layout must never leave the chat hidden with no way back.
  useEffect(() => {
    if (!hasDocument) showChat()
  }, [hasDocument])
  useEffect(showChat, [])

  return { sidePanel, chatPanel, sideCollapsed, setSideCollapsed, wide, setWide, toggleSide, toggleWide, showChat }
}
