import { describe, expect, it } from 'vitest'
import { linkCitations, parseCite } from './cite'
import { shortDate, titleFor } from './chatTitle'
import { fileKind, locateLines, stockOf } from './lines'

describe('linkCitations', () => {
  it('links a PDF page citation', () => {
    const out = linkCitations('NIM fell [stocks/HDFCBANK/filings/AR-2025.pdf p.45] last year.')
    expect(out).toContain('[AR-2025.pdf p.45](cite:open?path=stocks%2FHDFCBANK%2Ffilings%2FAR-2025.pdf&page=45)')
    expect(out.endsWith('last year.')).toBe(true)
  })

  it('links a markdown line citation without a page', () => {
    const out = linkCitations('See [stocks/TCS/thesis.md L10-14].')
    expect(out).toContain('[thesis.md L10-14](cite:open?path=stocks%2FTCS%2Fthesis.md)')
  })

  it('handles page lists and file names with spaces', () => {
    const out = linkCitations('[stocks/TCS/calls/Q3 call.pdf pp.4,7]')
    expect(out).toContain('page=4')
    expect(out).toContain('page=7')
    expect(out).toContain('Q3 call.pdf p.4')
  })

  it('links the exact forms found in generated files', () => {
    const one = linkCitations('x [stocks/RRKABEL/calls/RRKABEL-concall-Q2FY27.pdf p.5] y')
    expect(one).toBe('x [RRKABEL-concall-Q2FY27.pdf p.5](cite:open?path=stocks%2FRRKABEL%2Fcalls%2FRRKABEL-concall-Q2FY27.pdf&page=5) y')
    expect(parseCite(/\((cite:[^)]+)\)/.exec(one)![1])).toEqual({ path: 'stocks/RRKABEL/calls/RRKABEL-concall-Q2FY27.pdf', page: 5 })
  })

  it('gives each page of a list its own pill', () => {
    const out = linkCitations('[stocks/TIINDIA/calls/TIINDIA-concall-Q2FY27.pdf p.5,9]')
    expect(out).toContain('[TIINDIA-concall-Q2FY27.pdf p.5](cite:open?path=stocks%2FTIINDIA%2Fcalls%2FTIINDIA-concall-Q2FY27.pdf&page=5) [9](cite:open?')
    expect(out).toContain('&page=9)')
  })

  it('handles ranges with spaces after commas', () => {
    const out = linkCitations('[stocks/TIINDIA/filings/TIINDIA-AR-FY26.pdf p.42-43, 163-164, 224-225, 227-228, 230]')
    const pages = [...out.matchAll(/page=(\d+)/g)].map((m) => Number(m[1]))
    expect(pages).toEqual([42, 163, 224, 227, 230])
    expect(out).toContain('[TIINDIA-AR-FY26.pdf p.42-43]')
    expect(out).toContain('[163-164]')
    expect(out).toContain('[230]')
  })

  it('links several citations in one table row', () => {
    const row = '| Growth | OK | a [stocks/A/calls/x.pdf p.3] b [stocks/A/filings/y.pdf p.9,12] |'
    expect([...linkCitations(row).matchAll(/\]\(cite:/g)].length).toBe(3)
  })

  it('links a bare path and leaves ordinary brackets alone', () => {
    expect(linkCitations('[stocks/TCS/risks.md]')).toContain('[risks.md](cite:')
    expect(linkCitations('see [1] and [note]')).toBe('see [1] and [note]')
  })

  it('round-trips through parseCite', () => {
    const href = /\((cite:[^)]+)\)/.exec(linkCitations('[stocks/A B/x.pdf p.3]'))![1]
    expect(parseCite(href)).toEqual({ path: 'stocks/A B/x.pdf', page: 3 })
    expect(parseCite('https://example.com')).toBeNull()
  })
})

describe('locateLines', () => {
  const src = ['# Title', '', 'First paragraph here.', '', '- **Bold** bullet one', '- bullet two', ''].join('\n')

  it('finds an exact passage', () => {
    expect(locateLines(src, 'First paragraph here.')).toEqual({ start: 3, end: 3 })
  })

  it('maps rendered text back through markdown syntax', () => {
    expect(locateLines(src, 'Bold bullet one\nbullet two')).toEqual({ start: 5, end: 6 })
  })

  it('returns null when nothing matches', () => {
    expect(locateLines(src, 'completely absent text')).toBeNull()
    expect(locateLines(src, '   ')).toBeNull()
  })
})

describe('path helpers', () => {
  it('classifies files', () => {
    expect(fileKind('a/b.PDF')).toBe('pdf')
    expect(fileKind('a/b.md')).toBe('markdown')
    expect(fileKind('a/b.csv')).toBe('text')
    expect(fileKind('a/b.xlsx')).toBe('other')
  })

  it('extracts the stock symbol', () => {
    expect(stockOf('stocks/TCS/thesis.md')).toBe('TCS')
    expect(stockOf('README.md')).toBeNull()
    expect(stockOf(null)).toBeNull()
  })
})

describe('titleFor', () => {
  it('names the built-in commands', () => {
    expect(titleFor('/first-look focus on cash')).toBe('First look')
    expect(titleFor('/reassess')).toBe('Reassess')
  })
  it('uses the first non-empty line, shortened', () => {
    expect(titleFor('\n  What is   the moat?\nmore')).toBe('What is the moat?')
    const t = titleFor('x'.repeat(100))
    expect(t.length).toBeLessThanOrEqual(58)
    expect(t.endsWith('…')).toBe(true)
  })
  it('falls back for blank text', () => {
    expect(titleFor('   ')).toBe('New chat')
  })
})
describe('shortDate', () => {
  it('shows a month and day for older dates, nothing for bad input', () => {
    const now = new Date('2026-12-28T12:00:00')
    expect(shortDate('2026-12-20T09:00:00', now)).toMatch(/20/)
    expect(shortDate('nonsense', now)).toBe('')
  })
})
