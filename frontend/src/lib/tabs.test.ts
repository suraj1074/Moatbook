import { describe, expect, it } from 'vitest'
import { MAX_TABS, activateTab, closeTab, openTab, setOf, tabLabels } from './tabs'
import type { TabsByStock } from './tabs'

const f = (n: number | string, stock = 'ABC') => `stocks/${stock}/sources/doc${n}.pdf`
const open = (sets: TabsByStock, path: string, nonce: number, o: { focus?: boolean; page?: number } = {}) =>
  openTab(sets, path, { focus: o.focus ?? true, page: o.page, nonce })

describe('openTab', () => {
  it('adds a tab and makes it active', () => {
    const { sets } = open({}, f(1), 1, { page: 4 })
    expect(setOf(sets, 'ABC')).toEqual({ tabs: [{ path: f(1), page: 4, nonce: 1 }], active: f(1) })
  })

  it('keeps tabs separate per company', () => {
    let { sets } = open({}, f(1), 1)
    sets = open(sets, f(1, 'XYZ'), 2).sets
    expect(setOf(sets, 'ABC').tabs).toHaveLength(1)
    expect(setOf(sets, 'XYZ').tabs).toHaveLength(1)
    expect(setOf(sets, 'NONE').tabs).toHaveLength(0)
  })

  it('re-opening the active file without a page changes nothing', () => {
    const { sets } = open({}, f(1), 1)
    expect(open(sets, f(1), 2).sets).toBe(sets)
  })

  it('a citation page on an open tab activates it and jumps', () => {
    let { sets } = open({}, f(1), 1)
    sets = open(sets, f(2), 2).sets
    sets = open(sets, f(1), 3, { page: 45 }).sets
    const set = setOf(sets, 'ABC')
    expect(set.active).toBe(f(1))
    expect(set.tabs.find((t) => t.path === f(1))).toMatchObject({ page: 45, nonce: 3 })
    expect(set.tabs).toHaveLength(2)
  })

  it('a background open does not change the active tab, but fills an empty viewer', () => {
    let { sets } = open({}, f(1), 1, { focus: false })
    expect(setOf(sets, 'ABC').active).toBe(f(1))
    sets = open(sets, f(2), 2, { focus: false }).sets
    expect(setOf(sets, 'ABC').active).toBe(f(1))
    expect(setOf(sets, 'ABC').tabs.map((t) => t.path)).toEqual([f(1), f(2)])
  })

  it('a background open of an existing tab is a no-op', () => {
    const { sets } = open({}, f(1), 1)
    expect(open(sets, f(1), 2, { focus: false }).sets).toBe(sets)
  })

  it('closes the least recently used tab beyond the limit, never the active or new one', () => {
    let sets: TabsByStock = {}
    for (let i = 1; i <= MAX_TABS; i++) sets = open(sets, f(i), i).sets
    // use tab 1 again so tab 2 is now the least recently used
    sets = activateTab(sets, 'ABC', f(1), 100)
    const res = open(sets, f('new'), 101)
    expect(res.evicted).toEqual([f(2)])
    const set = setOf(res.sets, 'ABC')
    expect(set.tabs).toHaveLength(MAX_TABS)
    expect(set.active).toBe(f('new'))
    expect(set.tabs.some((t) => t.path === f(1))).toBe(true)
  })

  it('a background tab beyond the limit does not evict the active tab', () => {
    let sets: TabsByStock = {}
    for (let i = 1; i <= MAX_TABS; i++) sets = open(sets, f(i), 1000 + i).sets
    sets = activateTab(sets, 'ABC', f(1), 2000) // active is the one with the lowest old nonce
    const res = open(sets, f('bg'), 2001, { focus: false })
    expect(res.evicted).toHaveLength(1)
    expect(res.evicted[0]).not.toBe(f(1))
    expect(setOf(res.sets, 'ABC').active).toBe(f(1))
  })
})

describe('activateTab and closeTab', () => {
  it('restores the remembered position when a tab is shown again', () => {
    let { sets } = open({}, f(1), 1)
    sets = open(sets, f(2), 2).sets
    sets = activateTab(sets, 'ABC', f(1), 3, { page: 120, zoom: 1.45, scroll: 900 })
    expect(setOf(sets, 'ABC').tabs.find((t) => t.path === f(1))).toMatchObject({ page: 120, zoom: 1.45, scroll: 900, nonce: 3 })
  })

  it('restores how far into the page a PDF was, but a citation goes to the top of its page', () => {
    let { sets } = open({}, f(1), 1)
    sets = open(sets, f(2), 2).sets
    sets = activateTab(sets, 'ABC', f(1), 3, { page: 12, offset: 0.4, zoom: 1.2 })
    expect(setOf(sets, 'ABC').tabs.find((t) => t.path === f(1))).toMatchObject({ page: 12, offset: 0.4 })
    sets = openTab(sets, f(1), { focus: true, nonce: 4, page: 30, view: { page: 12, offset: 0.4 } }).sets
    expect(setOf(sets, 'ABC').tabs.find((t) => t.path === f(1))).toMatchObject({ page: 30, offset: undefined })
  })
  it('closing the active tab shows the most recently used remaining one', () => {
    let { sets } = open({}, f(1), 1)
    sets = open(sets, f(2), 2).sets
    sets = open(sets, f(3), 3).sets
    sets = activateTab(sets, 'ABC', f(1), 4)
    sets = activateTab(sets, 'ABC', f(2), 5)
    sets = closeTab(sets, 'ABC', f(2), undefined, 6)
    expect(setOf(sets, 'ABC').active).toBe(f(1))
  })

  it('closing a background tab keeps the active one; closing the last leaves none', () => {
    let { sets } = open({}, f(1), 1)
    sets = open(sets, f(2), 2).sets
    sets = closeTab(sets, 'ABC', f(1))
    expect(setOf(sets, 'ABC')).toMatchObject({ active: f(2) })
    sets = closeTab(sets, 'ABC', f(2))
    expect(setOf(sets, 'ABC')).toEqual({ tabs: [], active: null })
  })
})

describe('tabLabels', () => {
  it('adds the folder only when names collide', () => {
    const tabs = [
      { path: 'stocks/A/sources/concalls/q1.pdf', nonce: 1 },
      { path: 'stocks/A/sources/presentations/q1.pdf', nonce: 2 },
      { path: 'stocks/A/thesis.md', nonce: 3 },
    ]
    expect(tabLabels(tabs)).toEqual({
      'stocks/A/sources/concalls/q1.pdf': 'q1.pdf · concalls',
      'stocks/A/sources/presentations/q1.pdf': 'q1.pdf · presentations',
      'stocks/A/thesis.md': 'thesis.md',
    })
  })
})

describe('a peer file', () => {
  const peers = { POLY: ['KEI'] }
  it('opens with the company being researched', async () => {
    const { homeOf } = await import('./tabs')
    expect(homeOf(f(1, 'KEI'), 'POLY', peers)).toBe('POLY')
    expect(homeOf(f(1, 'POLY'), 'POLY', peers)).toBe('POLY')
    expect(homeOf(f(1, 'KEI'), 'KEI', peers)).toBe('KEI')        // reading the peer itself
    expect(homeOf(f(1, 'TCS'), 'POLY', peers)).toBe('TCS')        // not a peer: its own company
    expect(homeOf(f(1, 'KEI'), null, peers)).toBe('KEI')
  })
  it('sits in the company tab set and is labelled with the peer symbol', () => {
    const { sets } = openTab({}, f(1, 'KEI'), { focus: true, nonce: 1, key: 'POLY' })
    expect(setOf(sets, 'POLY').tabs.map((t) => t.path)).toEqual([f(1, 'KEI')])
    expect(setOf(sets, 'KEI').tabs).toHaveLength(0)
    expect(tabLabels(setOf(sets, 'POLY').tabs, 'POLY')[f(1, 'KEI')]).toBe('KEI · doc1.pdf')
    expect(tabLabels([{ path: f(1, 'POLY'), nonce: 1 }], 'POLY')[f(1, 'POLY')]).toBe('doc1.pdf')
  })
  it('is found from the tree, also when the peer is a company of its own', async () => {
    const { peerMap } = await import('./tabs')
    const node = (name: string, extra = {}) => ({ name, path: `stocks/${name}`, type: 'dir' as const, is_stock: true, ...extra })
    expect(peerMap([node('POLY', { peers: [node('KEI')] }), node('HAV', { peers: [node('KEI')], peer_symbols: ['KEI', 'TCS'] }), node('TCS')])).toEqual({
      POLY: ['KEI'], HAV: ['KEI', 'TCS'],
    })
  })
})
