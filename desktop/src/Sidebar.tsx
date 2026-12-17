import {
  AudioLines,
  Box,
  FileText,
  Inbox,
  Mic,
  Radio,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react'
import { Button, ThemeSelect } from './shared/ui/Controls'
import etch from './assets/etch.svg'
import styles from './App.module.css'

export function Sidebar({
  recent,
  open,
  list,
  collapsed,
  toggle,
}: {
  recent: { id: string; title: string }[]
  open: (id: string) => void
  list?: () => void
  collapsed: boolean
  toggle: () => void
}) {
  const focusText = () => document.querySelector<HTMLElement>('main')?.focus()
  return (
    <aside className={styles.sidebar} aria-label="Боковая панель">
      <div className={styles.brand}>
        <svg
          width="32"
          height="32"
          viewBox="0 0 36 36"
          fill="none"
          strokeWidth="3.8"
          strokeLinecap="round"
          aria-hidden="true"
        >
          <path stroke="#ad8bff" d="M3 16v5m6-11v16m6-22v27" />
          <path stroke="#9061fb" d="M21 10v16m6-13v10" />
          <path stroke="#54dfd4" d="M33 16v4" />
        </svg>
        {!collapsed && 'Voice Desk'}
      </div>
      <nav aria-label="Разделы">
        <Button
          icon={Radio}
          label="Live"
          compact={collapsed}
          disabled
          title="Live · в будущей версии"
        />
        <Button
          icon={Mic}
          label="Диктовка"
          compact={collapsed}
          disabled
          title="Диктовка · в будущей версии"
        />
        <Button
          icon={FileText}
          label="Расшифровки"
          compact={collapsed}
          aria-current="page"
          onClick={list ?? focusText}
        />
        <Button
          icon={Inbox}
          label="Входящие"
          compact={collapsed}
          disabled
          title="Входящие · в будущей версии"
        />
        <Button
          icon={Box}
          label="Модели"
          compact={collapsed}
          disabled
          title="Модели · в будущей версии"
        />
      </nav>
      {recent.length > 0 && !collapsed && (
        <>
          <p className={styles.label}>Недавние</p>
          {recent.map((c) => (
            <Button
              key={c.id}
              icon={AudioLines}
              title={c.title}
              label={c.title}
              className={styles.recent}
              onClick={() => open(c.id)}
            />
          ))}
        </>
      )}
      <div className={styles.art}>{!collapsed && <img src={etch} alt="" />}</div>
      <div className={styles.bottom}>
        <ThemeSelect compact={collapsed} />
        <Button
          icon={collapsed ? PanelLeftOpen : PanelLeftClose}
          label={collapsed ? 'Развернуть панель' : 'Свернуть панель'}
          compact={collapsed}
          aria-expanded={!collapsed}
          onClick={toggle}
        />
      </div>
    </aside>
  )
}
