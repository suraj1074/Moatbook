export interface TreeNode {
  name: string
  path: string
  type: 'dir' | 'file'
  size?: number
  is_stock?: boolean
  /** a folder kept only to compare against another company; it is listed under that company */
  is_peer?: boolean
  /** on a company: its reference peers */
  peers?: TreeNode[]
  /** on a company: the symbols of all its peers, including those listed as companies of their own */
  peer_symbols?: string[]
  children?: TreeNode[]
}

export interface Chip {
  id: string
  file: string
  text: string
  start_line?: number | null
  end_line?: number | null
  page?: number | null
  end_page?: number | null
  /** the user's own question about this passage */
  question?: string
}

/** A passage selected in a document, before the user has written a question about it. */
export type Passage = Omit<Chip, 'id' | 'question'>

export interface ToolStep {
  id: string
  name: string
  input: Record<string, unknown>
  status: 'running' | 'ok' | 'error'
  summary?: string
  /** characters of the tool call received so far, while the model is still writing it */
  chars?: number
}

export interface FileEdit {
  path: string
  summary: string
  diff: string
  additions: number
  deletions: number
  created: boolean
}

export interface ChatMeta {
  id: string
  title: string
  created: string
  updated: string
  count: number
}

export interface Usage {
  input: number
  output: number
  cache_read: number
  cache_write: number
  model: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  text: string
  /** the model's reasoning summary, streamed while it works */
  thinking?: string
  chips?: Chip[]
  steps?: ToolStep[]
  edits?: FileEdit[]
  error?: string
  usage?: Usage
  streaming?: boolean
  startedAt?: number
  lastEventAt?: number
}

export interface ModelInfo {
  key: string
  label: string
}

export interface OpenDoc {
  path: string
  page?: number
  /** bumps when the same file is re-opened at a new page; also orders tabs by recent use */
  nonce: number
  /** where a background tab was left, restored when it is shown again */
  zoom?: number
  scroll?: number
  /** PDF: how far into the page the reader was, as a fraction of the page height (0 = its top) */
  offset?: number
}

export type ChatEvent =
  | { type: 'text_delta'; text: string }
  | { type: 'thinking_delta'; text: string }
  | { type: 'tool_start'; id: string; name: string; input: Record<string, unknown> }
  | { type: 'tool_end'; id: string; name: string; ok: boolean; summary: string }
  | ({ type: 'usage' } & Usage)
  | { type: 'tool_progress'; id: string; name: string; chars: number; path: string | null }
  | { type: 'files_changed'; paths: string[] }
  | ({ type: 'file_edited' } & FileEdit)
  | { type: 'error'; message: string }
  | { type: 'done' }
