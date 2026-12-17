import { test, expect, _electron as electron } from '@playwright/test'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

test('keyboard, theme changes and window state survive a restart', async () => {
  const profile = await mkdtemp(join(tmpdir(), 'studio-layout-'))
  const launch = () =>
    electron.launch({
      env: { ...process.env, VOICE_DESK_DEMO: '1' },
      args: [resolve('.'), '--user-data-dir=' + profile],
    })
  try {
    const app = await launch()
    let bounds
    try {
      const page = await app.firstWindow()
      await expect(page.getByLabel('Реплика 1')).toBeVisible()
      const select = page.getByLabel('Тема оформления')
      const background = () =>
        page.locator('html').evaluate((node) => getComputedStyle(node).backgroundColor)
      await expect.poll(background).toBe('rgb(17, 17, 25)')
      await select.selectOption('system')
      await page.emulateMedia({ colorScheme: 'light' })
      await expect.poll(background).toBe('rgb(252, 252, 255)')
      await page.emulateMedia({ colorScheme: 'dark' })
      await expect.poll(background).toBe('rgb(17, 17, 25)')
      await select.selectOption('light')
      await expect.poll(background).toBe('rgb(252, 252, 255)')
      const collapse = page.getByRole('button', { name: 'Свернуть панель' })
      if (await collapse.isVisible()) {
        await collapse.focus()
        await page.keyboard.press('Enter')
      }
      await expect(page.getByRole('button', { name: 'Развернуть панель' })).toBeVisible()
      await page.keyboard.press('Shift+Tab')
      await expect(select).toBeFocused()
      await app.evaluate(({ BrowserWindow }) => {
        const w = BrowserWindow.getAllWindows()[0]!
        w.setBounds({ width: 980, height: 660, x: 20, y: 25 })
      })
      await expect.poll(() => page.evaluate(() => innerWidth)).toBeLessThan(1000)
      bounds = await app.evaluate(({ BrowserWindow }) =>
        BrowserWindow.getAllWindows()[0]!.getNormalBounds(),
      )
      await page.getByLabel('Реплика 1').fill('Строка\n'.repeat(60))
      await expect(page.getByRole('contentinfo')).toBeInViewport()
      expect(await page.locator('main').evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(
        true,
      )
    } finally {
      await app.close()
    }
    const again = await launch()
    try {
      const page = await again.firstWindow()
      await expect(page.getByLabel('Тема оформления')).toHaveValue('light')
      await expect(page.getByRole('button', { name: 'Развернуть панель' })).toBeVisible()
      const restored = await again.evaluate(({ BrowserWindow }) =>
        BrowserWindow.getAllWindows()[0]!.getNormalBounds(),
      )
      // Windows rounds logical coordinates on displays with fractional scaling.
      for (const field of ['x', 'y', 'width', 'height'] as const) {
        expect(Math.abs(restored[field] - bounds[field])).toBeLessThanOrEqual(1)
      }
    } finally {
      await again.close()
    }
  } finally {
    await rm(profile, { recursive: true, force: true, maxRetries: 4 })
  }
})
