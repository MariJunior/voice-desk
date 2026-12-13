import { useEffect, useRef, useState } from 'react'
import type { Transcript } from '../shared/desktop'
import styles from './App.module.css'

function explain(error: unknown) {
  const message = String(error)
  if (message.includes('conflict'))
    return 'Версия изменилась. Скопируйте свои правки и откройте запись заново.'
  if (message.includes('database'))
    return 'База правок недоступна. Проверьте место на диске и повторите сохранение.'
  if (message.includes('invalidSource')) return 'Не удалось прочитать тестовую расшифровку.'
  if (message.includes('timeout'))
    return 'Python не ответил вовремя. Проверьте сохранённую версию после перезапуска.'
  return 'Нет связи с Python. Проверьте VOICE_DESK_PYTHON и перезапустите приложение.'
}

export function App() {
  const [doc, setDoc] = useState<Transcript>()
  const [error, setError] = useState('')
  useEffect(() => {
    const api = window.voiceDesk
    if (!api) return
    let active = true
    api.open().then(
      (result) => {
        if (active) setDoc(result)
      },
      (err) => {
        if (active) setError(explain(err))
      },
    )
    return () => {
      active = false
    }
  }, [])
  return (
    <main className={styles.screen}>
      <header>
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
        <h1>Voice Desk Studio</h1>
        <span>Демо</span>
      </header>
      {doc ? (
        <Editor initial={doc} />
      ) : (
        <p role="status">
          {window.voiceDesk ? error || 'Открываем запись…' : 'Нет связи с Electron'}
        </p>
      )}
    </main>
  )
}

function timestamp(ms: number) {
  const seconds = Math.floor(ms / 1000)
  return [Math.floor(seconds / 60), seconds % 60]
    .map((value) => String(value).padStart(2, '0'))
    .join(':')
}

function Editor({ initial }: { initial: Transcript }) {
  const audio = useRef<HTMLAudioElement>(null)
  const [saved, setSaved] = useState(() => ({
    revision: initial.revision,
    texts: initial.segments.map((s) => s.text),
  }))
  const [texts, setTexts] = useState(saved.texts)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [mediaError, setMediaError] = useState('')
  const dirty = texts.some((text, i) => text !== saved.texts[i])

  async function save() {
    if (!window.voiceDesk || saving || !dirty) return
    setSaving(true)
    setError('')
    try {
      const { revision } = await window.voiceDesk.save({
        id: initial.id,
        revision: saved.revision,
        texts,
      })
      setSaved({ revision, texts })
    } catch (err) {
      setError(explain(err))
    } finally {
      setSaving(false)
    }
  }

  async function play(ms: number) {
    const player = audio.current
    if (!player) return
    setMediaError('')
    try {
      player.currentTime = ms / 1000
      await player.play()
    } catch {
      setMediaError('Не удалось воспроизвести демозапись. Текст доступен для правки.')
    }
  }

  return (
    <>
      <div className={styles.title}>
        <h2>{initial.title}</h2>
        <span role="status">
          {saving ? 'Сохраняю…' : dirty ? 'Есть несохранённые изменения' : 'Сохранено'}
        </span>
        <button disabled={saving || !dirty} onClick={save}>
          Сохранить
        </button>
      </div>
      <p>Нажмите на время, чтобы услышать ноту. Исправьте текст и сохраните его перед закрытием.</p>
      <div className={styles.lines}>
        {initial.segments.map((s, i) => (
          <div key={s.id}>
            <button
              onClick={() => play(s.startMs)}
              aria-label={'Слушать с ' + timestamp(s.startMs)}
            >
              {timestamp(s.startMs)}
            </button>
            <textarea
              rows={2}
              maxLength={10000}
              aria-label={'Реплика ' + (i + 1)}
              value={texts[i]}
              onChange={(event) => {
                const value = event.currentTarget.value
                setTexts((current) => current.map((text, index) => (index === i ? value : text)))
              }}
            />
          </div>
        ))}
      </div>
      {error && <p role="alert">{error}</p>}
      <audio
        ref={audio}
        controls
        preload="auto"
        aria-label="Три ноты"
        src="voice-media://demo/audio"
        onError={() => setMediaError('Демозвук недоступен. Текст можно редактировать.')}
      />
      {mediaError && <p role="alert">{mediaError}</p>}
    </>
  )
}
