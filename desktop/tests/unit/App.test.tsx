import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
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
it('identifies an isolated desktop session', () => {
  vi.stubGlobal('voiceDesk', { platform: 'win32' })
  render(<App />)
  expect(screen.getByRole('status')).toHaveTextContent('Рабочая библиотека не подключена')
})
