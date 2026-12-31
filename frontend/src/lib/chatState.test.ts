import { describe, expect, it } from 'vitest'
import { applyChatEvent, forSaving } from './chatState'
import type { ChatEvent, ChatMessage } from '../types'

const reply = (extra: Partial<ChatMessage> = {}): ChatMessage => ({ id: 'a', role: 'assistant', text: '', streaming: true, ...extra })
const apply = (events: ChatEvent[], start = reply()) => events.reduce(applyChatEvent, start)

describe('applyChatEvent', () => {
  it('appends streamed text and reasoning', () => {
    const m = apply([
      { type: 'thinking_delta', text: 'Check ' },
      { type: 'thinking_delta', text: 'margins.' },
      { type: 'text_delta', text: 'Margins ' },
      { type: 'text_delta', text: 'rose.' },
    ])
    expect(m.thinking).toBe('Check margins.')
    expect(m.text).toBe('Margins rose.')
  })

  it('follows a tool call from start to end', () => {
    const m = apply([
      { type: 'tool_start', id: 't1', name: 'read_file', input: { path: 'stocks/TCS/thesis.md' } },
      { type: 'tool_end', id: 't1', name: 'read_file', ok: true, summary: 'Read 40 lines' },
    ])
    expect(m.steps).toEqual([{ id: 't1', name: 'read_file', input: { path: 'stocks/TCS/thesis.md' }, status: 'ok', summary: 'Read 40 lines' }])
  })

  it('marks a failed tool call', () => {
    const m = apply([
      { type: 'tool_start', id: 't1', name: 'read_file', input: {} },
      { type: 'tool_end', id: 't1', name: 'read_file', ok: false, summary: 'Error: not found' },
    ])
    expect(m.steps?.[0].status).toBe('error')
  })

  it('shows a call that is still being written, then fills in its arguments', () => {
    let m = apply([{ type: 'tool_progress', id: 't1', name: 'write_file', chars: 800, path: null }])
    expect(m.steps).toEqual([{ id: 't1', name: 'write_file', input: {}, status: 'running', chars: 800 }])
    m = apply(
      [
        { type: 'tool_progress', id: 't1', name: 'write_file', chars: 2400, path: 'stocks/TCS/thesis.md' },
        { type: 'tool_start', id: 't1', name: 'write_file', input: { path: 'stocks/TCS/thesis.md', content: '...' } },
      ],
      m,
    )
    expect(m.steps).toHaveLength(1)
    expect(m.steps?.[0]).toMatchObject({ status: 'running', input: { path: 'stocks/TCS/thesis.md', content: '...' } })
  })

  it('keeps the edit the AI made, and the usage and error it reports', () => {
    const edit = { path: 'stocks/TCS/thesis.md', summary: 'Updated', diff: '+x', additions: 1, deletions: 0, created: false }
    const m = apply([
      { type: 'file_edited', ...edit },
      { type: 'usage', input: 10, output: 5, cache_read: 2, cache_write: 0, model: 'sonnet' },
      { type: 'error', message: 'cut off' },
    ])
    expect(m.edits).toEqual([edit])
    expect(m.usage).toEqual({ input: 10, output: 5, cache_read: 2, cache_write: 0, model: 'sonnet' })
    expect(m.error).toBe('cut off')
  })

  it('leaves the reply alone for events that are not about it', () => {
    const start = reply({ text: 'hi' })
    expect(apply([{ type: 'files_changed', paths: ['a.md'] }, { type: 'done' }], start)).toBe(start)
  })
})

describe('forSaving', () => {
  it('never saves a message as still streaming', () => {
    expect(forSaving([reply({ streaming: true })])[0].streaming).toBe(false)
  })
})
