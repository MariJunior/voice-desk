import type { ButtonHTMLAttributes } from 'react'
import { Monitor, Moon, Sun, type LucideIcon } from 'lucide-react'
import { useLayoutEffect, useState } from 'react'
import styles from './Controls.module.css'

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  icon: LucideIcon
  label: string
  compact?: boolean
  primary?: boolean
}

export function Button({
  icon: Icon,
  label,
  compact = false,
  primary = false,
  className = '',
  ...props
}: ButtonProps) {
  return (
    <button
      type="button"
      className={[
        primary ? styles.primary : styles.action,
        compact ? styles.icon : '',
        className,
      ].join(' ')}
      aria-label={label}
      title={compact ? label : undefined}
      {...props}
    >
      <Icon size={18} aria-hidden="true" />
      {!compact && label}
    </button>
  )
}

const themes = {
  dark: { title: 'Тёмная', icon: Moon },
  light: { title: 'Светлая', icon: Sun },
  system: { title: 'Системная', icon: Monitor },
}
type Theme = keyof typeof themes
function readTheme(): Theme {
  const saved = localStorage.getItem('theme')
  return saved === 'light' || saved === 'system' ? saved : 'dark'
}

export function ThemeSelect({ compact = false }: { compact?: boolean }) {
  const [theme, setTheme] = useState(readTheme)
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('theme', theme)
  }, [theme])
  const { icon: Icon, title } = themes[theme]
  return (
    <label className={styles.theme} title={title + ' тема'}>
      <Icon size={18} aria-hidden="true" />
      <select
        aria-label="Тема оформления"
        value={theme}
        onChange={(event) => setTheme(event.target.value as Theme)}
        className={compact ? styles.hiddenSelect : undefined}
      >
        {Object.entries(themes).map(([id, item]) => (
          <option key={id} value={id}>
            {item.title} тема
          </option>
        ))}
      </select>
    </label>
  )
}
