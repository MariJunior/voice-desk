import styles from './App.module.css'

export function App() {
  return (
    <main className={styles.screen}>
      <svg
        width="54"
        height="54"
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
      <h1>Voice Desk Studio</h1>
      <p role="status">
        {window.voiceDesk
          ? 'Тестовое окно · Рабочая библиотека не подключена'
          : 'Нет связи с Electron'}
      </p>
    </main>
  )
}
