export interface TreeNode {
  name: string
  path: string
  type: 'dir' | 'file'
  size?: number
  is_stock?: boolean
  children?: TreeNode[]
}
