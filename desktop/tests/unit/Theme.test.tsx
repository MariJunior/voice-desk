import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { ThemeSelect } from '../../src/shared/ui/Controls'
afterEach(() => {
  cleanup()
  localStorage.clear()
  delete document.documentElement.dataset.theme
})
it('uses dark by default and remembers system or light mode across remounts', () => {
  localStorage.setItem('theme', 'unknown')
  const first = render(<ThemeSelect />)
  expect(document.documentElement.dataset.theme).toBe('dark')
  for (const value of ['light', 'system']) {
    fireEvent.change(screen.getByLabelText('Тема оформления'), { target: { value } })
    expect(document.documentElement.dataset.theme).toBe(value)
  }
  first.unmount()
  render(<ThemeSelect compact />)
  expect((screen.getByRole('combobox') as HTMLSelectElement).value).toBe('system')
})
