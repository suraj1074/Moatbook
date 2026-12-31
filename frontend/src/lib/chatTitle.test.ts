import { describe, expect, it } from 'vitest'
import { shortDate, titleFor } from './chatTitle'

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
