import type { CSSProperties } from 'react'
import { hueOf, initialsOf } from '../lib/avatar'

export function Avatar({ symbol, large = false }: { symbol: string; large?: boolean }) {
  return (
    <span className={`avatar ${large ? 'lg' : ''}`} style={{ ['--h' as string]: hueOf(symbol) } as CSSProperties} aria-hidden>
      {initialsOf(symbol)}
    </span>
  )
}
