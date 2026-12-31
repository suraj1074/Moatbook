import { describe, expect, it } from 'vitest'
import { describeStep } from './steps'
import type { ToolStep } from '../types'

const step = (name: string, input: Record<string, unknown> = {}, extra: Partial<ToolStep> = {}): ToolStep => ({
  id: '1', name, input, status: 'ok', ...extra,
})

describe('describeStep', () => {
  it('names the page a PDF read starts on and opens it there', () => {
    expect(describeStep(step('read_file', { path: 'stocks/TCS/sources/ar.pdf', start: 12, end: 14 }))).toEqual({
      label: 'Read ar.pdf p.12-14', path: 'stocks/TCS/sources/ar.pdf', page: 12,
    })
  })

  it('names the lines of a text read', () => {
    expect(describeStep(step('read_file', { path: 'stocks/TCS/thesis.md', start: 3, end: 9 })).label).toBe('Read thesis.md L3-9')
  })

  it('says what a search looked for', () => {
    expect(describeStep(step('search_in_file', { path: 'stocks/TCS/sources/ar.pdf', query: 'capex' })).label).toBe('Searched ar.pdf for “capex”')
    expect(describeStep(step('search_documents', { stock: 'tcs', query: 'capex' })).label).toBe('Searched TCS for “capex”')
  })

  it('shows a file as being written, with its size, while the model is still writing it', () => {
    const s = step('write_file', { path: 'stocks/TCS/thesis.md' }, { status: 'running', chars: 2500 })
    expect(describeStep(s).label).toBe('Writing thesis.md · 2.5k chars')
  })

  it('does not know the file yet while the model is writing the call', () => {
    expect(describeStep(step('read_file', {}, { status: 'running' })).label).toBe('Reading a file…')
  })

  it('links a downloaded document to the file it saved', () => {
    const s = step('download_document', { label: 'AR 2025' }, { summary: 'Saved stocks/TCS/sources/annual-reports/ar25.pdf (3 MB)' })
    expect(describeStep(s)).toEqual({ label: 'Downloaded ar25.pdf', path: 'stocks/TCS/sources/annual-reports/ar25.pdf' })
  })

  it('shows how a failure looks, and falls back to a readable name for data tools', () => {
    expect(describeStep(step('edit_file', { path: 'stocks/TCS/research/x.md' }, { status: 'error' })).label).toBe('Edit failed (x.md)')
    expect(describeStep(step('get_recent_news', { symbol: 'TCS' })).label).toBe('Fetched recent news · TCS')
  })
})

describe('describeStep for add_peer', () => {
  it('names the peer being added', () => {
    expect(describeStep(step('add_peer', { stock: 'POLYCAB', peer: 'kei' })).label).toBe('Added peer KEI')
    expect(describeStep(step('add_peer', { peer: 'KEI' }, { status: 'running' })).label).toBe('Adding peer KEI…')
  })
})
