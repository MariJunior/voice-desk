import type { Rectangle } from 'electron'

function clamp(n: number, min: number, max: number) {
  return Math.min(max, Math.max(min, n))
}

export function windowPlacement(
  saved: Partial<Rectangle> | null,
  primary: Rectangle,
  screens: Rectangle[],
) {
  const valid =
    saved &&
    [saved.x, saved.y, saved.width, saved.height].every(Number.isSafeInteger) &&
    Number(saved.width) > 0 &&
    Number(saved.height) > 0
  const prev = valid ? (saved as Rectangle) : undefined
  // Match by visible area in Electron's device-independent coordinates.
  let best = 0
  let area = primary
  if (prev) {
    for (const rect of screens) {
      const x = Math.min(prev.x + prev.width, rect.x + rect.width) - Math.max(prev.x, rect.x)
      const y = Math.min(prev.y + prev.height, rect.y + rect.height) - Math.max(prev.y, rect.y)
      if (x > 0 && y > 0 && x * y > best) {
        best = x * y
        area = rect
      }
    }
  }
  const minWidth = Math.min(area.width, 960)
  const minHeight = Math.min(area.height, 640)
  const width = clamp(prev?.width ?? 1160, minWidth, area.width)
  const height = clamp(prev?.height ?? 760, minHeight, area.height)
  return {
    width,
    height,
    minWidth,
    minHeight,
    x:
      best && prev
        ? clamp(prev.x, area.x, area.x + area.width - width)
        : area.x + Math.floor((area.width - width) / 2),
    y:
      best && prev
        ? clamp(prev.y, area.y, area.y + area.height - height)
        : area.y + Math.floor((area.height - height) / 2),
  }
}
