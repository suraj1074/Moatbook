import { describe, expect, it } from 'vitest'
import { candidateRows } from './company'
import type { Candidate } from './company'

const found: Candidate[] = [{ symbol: 'POLYCAB', name: 'Polycab India Ltd', added: false }]

describe('candidateRows', () => {
  it('lists the search results, then what was typed as a symbol', () => {
    expect(candidateRows('poly', found, false)).toEqual([...found, { symbol: 'POLY', added: false, manual: true }])
  })

  it('does not offer the typed symbol when the search already found it', () => {
    expect(candidateRows('polycab', found, false)).toEqual(found)
  })

  it('waits for the search before offering the typed symbol', () => {
    expect(candidateRows('poly', found, true)).toEqual(found)
  })

  it('does not offer text that cannot be a symbol', () => {
    expect(candidateRows('poly cab', found, false)).toEqual(found)
    expect(candidateRows('/etc', [], false)).toEqual([])
    expect(candidateRows('', [], false)).toEqual([])
  })

  it('accepts symbols with & . _ -', () => {
    expect(candidateRows('m&m', [], false)).toEqual([{ symbol: 'M&M', added: false, manual: true }])
  })
})
