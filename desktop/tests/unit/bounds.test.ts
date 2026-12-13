import { expect, it } from 'vitest'
import { windowPlacement } from '../../electron/main/bounds'
const primary = { x: 0, y: 0, width: 1440, height: 860 }
const left = { ...primary, x: -1440 }
const saved = { x: -1400, y: 10, width: 980, height: 700 }
it('restores a window on a secondary display left of the primary', () => {
  expect(windowPlacement(saved, primary, [primary, left])).toMatchObject(saved)
})
it('recenters after a display disconnects and ignores malformed preferences', () => {
  expect(windowPlacement(saved, primary, [primary])).toMatchObject({ x: 230, y: 80 })
  expect(windowPlacement({ x: NaN }, primary, [primary])).toMatchObject({ x: 140, y: 50 })
})
it('fits a smaller work area at high DPI', () => {
  const small = { x: 10, y: 15, width: 920, height: 510 }
  expect(windowPlacement({ ...saved, x: 20 }, small, [small])).toMatchObject({
    ...small,
    minWidth: 920,
    minHeight: 510,
  })
})
