import { describe, expect, it } from 'vitest'
import { locateLines } from './locate'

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
