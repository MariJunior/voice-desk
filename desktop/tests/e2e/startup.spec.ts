import { test, expect, _electron as electron } from '@playwright/test'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

async function createProfile() {
  return mkdtemp(join(tmpdir(), 'voice-desk-e2e-'))
}

test('plays a timestamp, saves and reopens without modifying the source', async () => {
  const profile = await createProfile()
  const launch = () =>
    electron.launch({
      env: { ...process.env, VOICE_DESK_DEMO: '1' },
      args: [resolve('.'), '--user-data-dir=' + profile],
    })
  const original = join(profile, 'demo-v1', 'whisperx-transcripts', 'Диалог', 'transcript.json')
  const digest = async () =>
    createHash('sha256')
      .update(await readFile(original))
      .digest('hex')
  const edit = 'Изменённая нота\nМи'
  let before: string
  try {
    const app = await launch()
    try {
      const page = await app.firstWindow()
      await expect(page.getByRole('heading', { name: 'Три ноты' })).toBeVisible()
      expect(await page.evaluate(() => [typeof process, typeof require])).toEqual([
        'undefined',
        'undefined',
      ])
      expect(
        await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0]!.isVisible()),
      ).toBe(true)
      await expect(page.locator('meta[http-equiv="Content-Security-Policy"]')).toHaveCount(1)
      before = await digest()
      const audio = page.locator('audio')
      await expect(audio).toHaveJSProperty('duration', 6)
      await audio.evaluate((el: HTMLAudioElement) => {
        el.muted = true
      })
      for (const second of [4, 0, 2]) {
        await page.getByRole('button', { name: 'Слушать с 00:0' + second }).click()
        await expect
          .poll(() => audio.evaluate((el: HTMLAudioElement) => (el.paused ? -1 : el.currentTime)))
          .toBeGreaterThan(second)
        expect(
          await audio.evaluate((el: HTMLAudioElement) => {
            el.pause()
            return el.currentTime
          }),
        ).toBeLessThan(second + 1.5)
      }
      await page.getByLabel('Реплика 2').fill(edit)
      await expect(page.getByRole('status')).toHaveText('Есть несохранённые изменения')
      await page.getByRole('button', { name: 'Сохранить' }).click()
      await expect(page.getByRole('status')).toHaveText('Сохранено')
      await expect(page.getByRole('button', { name: 'Сохранить' })).toBeDisabled()
    } finally {
      await app.close()
    }
    const reopened = await launch()
    try {
      const page = await reopened.firstWindow()
      await expect(page.getByLabel('Реплика 2')).toHaveValue(edit)
      expect(await digest()).toBe(before)
      const conflict = await page.evaluate(async () => {
        const api = window.voiceDesk!
        const current = await api.open()
        await api.save({ id: current.id, revision: current.revision, texts: ['a', 'b', 'c'] })
        return current.revision
      })
      expect(conflict).toBe(1)
      await page.getByLabel('Реплика 1').fill('Локальная правка')
      await page.getByRole('button', { name: 'Сохранить' }).click()
      await expect(page.getByRole('alert')).toContainText('Версия изменилась')
      await expect(page.getByLabel('Реплика 1')).toHaveValue('Локальная правка')
      expect(await digest()).toBe(before)
    } finally {
      await reopened.close()
    }
  } finally {
    await rm(profile, { recursive: true, force: true, maxRetries: 4 })
  }
})

test('reports an unavailable Python executable', async () => {
  const profile = await createProfile()
  try {
    const app = await electron.launch({
      args: [resolve('.'), '--user-data-dir=' + profile],
      env: { ...process.env, VOICE_DESK_DEMO: '1', VOICE_DESK_PYTHON: join(profile, 'absent.exe') },
    })
    try {
      const page = await app.firstWindow()
      await expect(page.getByRole('status')).toContainText('Нет связи с Python')
    } finally {
      await app.close()
    }
  } finally {
    await rm(profile, { recursive: true, force: true, maxRetries: 4 })
  }
})
