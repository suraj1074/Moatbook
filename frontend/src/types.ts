export interface TreeNode {
  name: string
  path: string
  type: 'dir' | 'file'
  size?: number
  is_stock?: boolean
  children?: TreeNode[]
}

export interface OpenDoc {
  path: string
  page?: number
  /** bumps when the same file is re-opened at a new page; also orders tabs by recent use */
  nonce: number
  /** where a background tab was left, restored when it is shown again */
  zoom?: number
  scroll?: number
}
