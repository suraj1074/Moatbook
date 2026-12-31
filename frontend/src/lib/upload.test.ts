import { describe, expect, it } from 'vitest'
import { uploadTarget } from './upload'
import type { TreeNode } from '../types'

const node = (path: string, is_stock = false): TreeNode => ({ name: path.split('/').pop() ?? '', path, type: 'dir', is_stock })

describe('uploadTarget', () => {
  it('files a drop on a company under sources/other', () => {
    expect(uploadTarget(node('stocks/TCS', true))).toBe('stocks/TCS/sources/other')
  })
  it('files a drop on sources/ itself under other', () => {
    expect(uploadTarget(node('stocks/TCS/sources'))).toBe('stocks/TCS/sources/other')
  })
  it('keeps the folder a file was dropped on', () => {
    expect(uploadTarget(node('stocks/TCS/sources/concalls'))).toBe('stocks/TCS/sources/concalls')
    expect(uploadTarget(node('stocks/TCS/research'))).toBe('stocks/TCS/research')
  })
})
