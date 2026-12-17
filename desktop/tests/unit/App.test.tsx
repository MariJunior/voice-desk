import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { App } from '../../src/App'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

it('reports a missing preload', () => {
  render(<App />)
  expect(screen.getByRole('status')).toHaveTextContent('Нет связи с Electron')
})

function setup(save: ReturnType<typeof vi.fn>) {
  vi.stubGlobal('voiceDesk', {
    list: async () => null,
    open: async () => ({
      id: 'demo',
      revision: 4,
      title: 'Пример',
      segments: [{ id: '0', text: 'Исходник', startMs: 0, endMs: 1500 }],
    }),
    save,
  })
  render(<App />)
  return screen.findByRole('textbox')
}

it('keeps unsaved input on a conflicting revision', async () => {
  const save = vi.fn().mockRejectedValue(new Error('conflict'))
  const field = await setup(save)
  fireEvent.change(field, { target: { value: 'Правка' } })
  fireEvent.click(screen.getByText('Сохранить'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Версия изменилась')
  expect(field).toHaveValue('Правка')
  expect(save).toHaveBeenCalledWith({ id: 'demo', revision: 4, texts: ['Правка'] })
})

it('keeps edits made during an in-flight save dirty', async () => {
  let finish!: (value: unknown) => void
  const save = vi.fn().mockImplementation(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  const field = await setup(save)
  fireEvent.change(field, { target: { value: 'Раз' } })
  fireEvent.click(screen.getByText('Сохранить'))
  fireEvent.change(field, { target: { value: 'Два' } })
  finish({ revision: 5 })
  expect(await screen.findByText('Есть несохранённые изменения')).toBeVisible()
  expect(field).toHaveValue('Два')
})
