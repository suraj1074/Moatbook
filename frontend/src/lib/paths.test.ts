import { describe, expect, it } from 'vitest'
import { fileKind, stockOf } from './paths'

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
