import type { ChatEvent, ChatMessage, ToolStep } from '../types'

/** A short random id for a message. */
export const uid = () => Math.random().toString(36).slice(2, 10)

/** A message as it is kept on disk: nothing is still streaming. */
export const forSaving = (messages: ChatMessage[]): ChatMessage[] => messages.map((m) => ({ ...m, streaming: false }))

/** Add or update one tool step, keeping the others. */
function upsertStep(steps: ToolStep[], id: string, update: (existing: ToolStep | undefined) => ToolStep): ToolStep[] {
  return steps.some((s) => s.id === id) ? steps.map((s) => (s.id === id ? update(s) : s)) : [...steps, update(undefined)]
}

/** What one event from the server does to the assistant's reply. Events that do not change the reply return it as it is. */
export function applyChatEvent(m: ChatMessage, ev: ChatEvent): ChatMessage {
  const steps = m.steps ?? []
  switch (ev.type) {
    case 'text_delta':
      return { ...m, text: m.text + ev.text }
    case 'thinking_delta':
      return { ...m, thinking: (m.thinking ?? '') + ev.text }
    case 'tool_progress': {
      // A long call (a big file) is still being written: its size grows, and its file is known once the path has been written.
      const path = ev.path ? { path: ev.path } : {}
      return {
        ...m,
        steps: upsertStep(steps, ev.id, (s) =>
          s ? { ...s, chars: ev.chars, input: { ...s.input, ...path } } : { id: ev.id, name: ev.name, input: path, status: 'running', chars: ev.chars },
        ),
      }
    }
    case 'tool_start':
      return {
        ...m,
        steps: upsertStep(steps, ev.id, (s) =>
          s ? { ...s, input: ev.input, status: 'running' } : { id: ev.id, name: ev.name, input: ev.input, status: 'running' },
        ),
      }
    case 'tool_end':
      return { ...m, steps: steps.map((s) => (s.id === ev.id ? { ...s, status: ev.ok ? 'ok' : 'error', summary: ev.summary } : s)) }
    case 'file_edited': {
      const { type: _type, ...edit } = ev
      return { ...m, edits: [...(m.edits ?? []), edit] }
    }
    case 'usage':
      return { ...m, usage: { input: ev.input, output: ev.output, cache_read: ev.cache_read, cache_write: ev.cache_write, model: ev.model } }
    case 'error':
      return { ...m, error: ev.message }
    default:
      return m
  }
}
