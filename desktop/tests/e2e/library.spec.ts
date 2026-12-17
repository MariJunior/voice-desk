import { test, expect, _electron as electron } from '@playwright/test'
import { mkdtemp, rm, writeFile, mkdir } from 'node:fs/promises'
import { execFileSync } from 'node:child_process'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

test('browse, refresh, link missing audio and reopen edits', async () => {
  test.setTimeout(60000)
  const profile = await mkdtemp(join(tmpdir(), 'studio-catalog-'))
  try {
    const python = process.env.VOICE_DESK_PYTHON || 'python'
    execFileSync(python, ['-B', 'tests/fixtures/demo_api.py', profile], { input: '' })
    const root = join(profile, 'demo-v1')
    const launch = () =>
      electron.launch({
        args: [resolve('.'), '--user-data-dir=' + profile],
        env: { ...process.env, VOICE_DESK_DEMO: '0', VOICE_DESK_ROOT: root },
      })
    const app = await launch()
    try {
      const page = await app.firstWindow()
      await expect(page.getByText('3 из 3')).toBeVisible()
      await page.getByLabel('Фильтр').selectOption('voices')
      await expect(page.getByText('1 из 3')).toBeVisible()
      await page.getByLabel('Фильтр').selectOption('')
      await page.getByRole('searchbox').fill('miss')
      await page.getByRole('button', { name: /missing/ }).click()
      await expect(page.getByRole('note')).toBeVisible()
      await app.evaluate(
        ({ dialog }, path) => {
          dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [path] })
        },
        join(root, 'incoming', 'Три ноты.wav'),
      )
      await page.getByText('Найти аудио').click()
      await expect(page.locator('audio')).toHaveJSProperty('duration', 6)
      await page.getByLabel('Реплика 1').fill('Исправлено')
      await page.getByRole('button', { name: 'Сохранить' }).click()
      await expect(page.getByRole('status')).toHaveText('Сохранено')
      await page.getByText('Все расшифровки').click()
      const folder = join(root, 'transcripts', 'Новая')
      await mkdir(folder)
      await writeFile(
        join(folder, 'transcript.json'),
        JSON.stringify({ segments: [{ start: 0, end: 1, text: 'Новая' }] }),
      )
      await page.getByText('Обновить').click()
      await expect(page.getByText('4 из 4')).toBeVisible()
      await page.getByLabel('Фильтр').selectOption('edited')
      await page
        .locator('main')
        .getByRole('button', { name: /missing/ })
        .click()
      await expect(page.getByLabel('Реплика 1')).toHaveValue('Исправлено')
    } finally {
      await app.close()
    }
    const again = await launch()
    try {
      const page = await again.firstWindow()
      await expect(page.getByLabel('Реплика 1')).toHaveValue('Исправлено')
      await expect(page.locator('audio')).toHaveJSProperty('duration', 6)
    } finally {
      await again.close()
    }
  } finally {
    await rm(profile, { recursive: true, force: true, maxRetries: 4 })
  }
})
