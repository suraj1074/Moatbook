import { describe, expect, it } from 'vitest'
import { chipLabel } from './chips'

const chip = (extra: object) => ({ id: '1', file: 'stocks/TCS/sources/q3.pdf', text: 'x', ...extra })

describe('chipLabel', () => {
  it('names a page or a range of pages', () => {
    expect(chipLabel(chip({ page: 12 }))).toBe('q3.pdf p.12')
    expect(chipLabel(chip({ page: 12, end_page: 13 }))).toBe('q3.pdf p.12-13')
    expect(chipLabel(chip({ page: 12, end_page: 12 }))).toBe('q3.pdf p.12')
  })
  it('names the lines of a text file', () => {
    expect(chipLabel(chip({ file: 'stocks/TCS/thesis.md', start_line: 3, end_line: 9 }))).toBe('thesis.md L3-9')
  })
  it('falls back to the file name', () => {
    expect(chipLabel(chip({}))).toBe('q3.pdf')
  })
})
