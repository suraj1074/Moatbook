import type { DragEvent } from 'react'
import type { TreeNode } from '../types'

/** Files dropped on a company or on sources/ itself are not filed by type; they go to sources/other. */
export function uploadTarget(node: TreeNode): string {
  if (node.is_stock) return `${node.path}/sources/other`
  if (/^stocks\/[^/]+\/sources$/.test(node.path)) return `${node.path}/other`
  return node.path
}

/** Is a file (not text or a link) being dragged? */
export function hasFiles(e: DragEvent): boolean {
  return Array.from(e.dataTransfer.types).includes('Files')
}
