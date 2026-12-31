/** A stable hue (0-359) for a symbol, used to colour its avatar. */
export function hueOf(symbol: string): number {
  let h = 0
  for (const ch of symbol) h = (h * 31 + ch.charCodeAt(0)) % 360
  return h
}

export function initialsOf(symbol: string): string {
  const letters = symbol.replace(/[^A-Za-z0-9]/g, '')
  return (letters.slice(0, 2) || '?').toUpperCase()
}
