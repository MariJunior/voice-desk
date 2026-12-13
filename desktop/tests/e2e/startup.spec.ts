import { test, expect, _electron as electron } from '@playwright/test'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

test('opens the built desktop shell in an isolated profile', async () => {
  const profile = await mkdtemp(join(tmpdir(), 'voice-desk-e2e-'))
  try {
    const app = await electron.launch({ args: [resolve('.'), '--user-data-dir=' + profile] })
    try {
      const page = await app.firstWindow()
      await expect(page.getByRole('heading')).toHaveText('Voice Desk Studio')
      await expect(page.getByRole('status')).toContainText('Рабочая библиотека не подключена')
      expect(await page.evaluate(() => [typeof process, typeof require])).toEqual([
        'undefined',
        'undefined',
      ])
      expect(
        await app.evaluate(({ BrowserWindow }) => {
          const win = BrowserWindow.getAllWindows()[0]!
          return win.isVisible()
        }),
      ).toBe(true)
      await expect(page.locator('meta[http-equiv="Content-Security-Policy"]')).toHaveCount(1)
    } finally {
      await app.close()
    }
  } finally {
    await rm(profile, { recursive: true, force: true, maxRetries: 4 })
  }
})
