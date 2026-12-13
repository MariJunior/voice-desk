import {
  AudioLines,
  Clock3,
  Save,
  Users,
  FileText,
  Play,
  Search,
  SlidersHorizontal,
} from 'lucide-react'
import { Sidebar } from './Sidebar'
import { Player, timestamp } from './Player'
import { Button } from './shared/ui/Controls'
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
  const [narrow, setNarrow] = useState(() => window.innerWidth <= 1050)
  const [override, setOverride] = useState<boolean | undefined>(() =>
    localStorage.getItem('sidebar') === 'collapsed' ? true : undefined,
  )
  useEffect(() => {
    const resize = () => {
      const compact = window.innerWidth <= 1050
      if (compact !== narrow)
        setOverride(localStorage.getItem('sidebar') === 'collapsed' ? true : undefined)
      setNarrow(compact)
    }
    window.addEventListener('resize', resize)
    return () => window.removeEventListener('resize', resize)
  }, [narrow])
  const collapsed = override ?? narrow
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
    <div className={styles.shell} data-collapsed={collapsed}>
      <Sidebar
        collapsed={collapsed}
        toggle={() => {
          if (collapsed) localStorage.removeItem('sidebar')
          else localStorage.setItem('sidebar', 'collapsed')
          setOverride(!collapsed)
        }}
        title={doc?.title}
      />
      <div className={styles.work}>
        {doc ? (
          <Editor initial={doc} />
        ) : (
          <main tabIndex={-1} className={styles.notice}>
            <p role="status">
              {window.voiceDesk ? error || 'Открываем запись…' : 'Нет связи с Electron'}
            </p>
          </main>
        )}
      </div>
    </div>
  )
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
  const [duration, setDuration] = useState(0)
  const [selected, setSelected] = useState(initial.segments[0]?.id)
  const speakers = [...new Set(initial.segments.map((s) => s.speaker).filter(Boolean))]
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
      <header className={styles.top}>
        <span>Voice Desk</span>
        <span>/</span>
        <b>Расшифровки</b>
        <span className={styles.demo}>Демо</span>
        <Button primary icon={Save} label="Сохранить" disabled={saving || !dirty} onClick={save} />
      </header>
      <main tabIndex={-1} className={styles.scroll}>
        <div className={styles.inner}>
          <div className={styles.heading}>
            <h1>{initial.title}</h1>
            <Button
              icon={Search}
              compact
              label="Найти и заменить"
              disabled
              title="Поиск появится на этапе 9"
            />
            <Button
              icon={SlidersHorizontal}
              compact
              label="Вид расшифровки"
              disabled
              title="Режимы просмотра появятся на этапе 5"
            />
          </div>
          <div className={styles.meta}>
            <span>
              <Clock3 size={15} />
              {duration ? timestamp(duration) : '—'}
            </span>
            <span>
              <AudioLines size={15} />
              Демозапись
            </span>
            <span>Русский</span>
            <span role="status">
              {saving ? 'Сохраняю…' : dirty ? 'Есть несохранённые изменения' : 'Сохранено'}
            </span>
          </div>
          <div className={styles.tabs}>
            <span>Текст</span>
            <button disabled title="Итоги появятся на этапе 10">
              Итоги
            </button>
            <div className={styles.tools}>
              <Button
                icon={Users}
                label="Говорящие"
                disabled
                title="Управление говорящими появится на этапе 6"
              />
              <Button
                icon={FileText}
                label="Сплошной текст"
                disabled
                title="Режимы просмотра появятся на этапе 5"
              />
            </div>
          </div>
          {initial.segments.map((s, i) => {
            const number = s.speaker ? speakers.indexOf(s.speaker) + 1 : 0
            return (
              <article
                key={s.id}
                data-selected={selected === s.id}
                data-speaker={number}
                className={styles.segment}
                onFocus={() => setSelected(s.id)}
              >
                {number > 0 && (
                  <div aria-hidden className={styles.avatar}>
                    {String(number).padStart(2, '0')}
                  </div>
                )}
                <div className={styles.content}>
                  <div className={styles.row}>
                    {number > 0 && <strong>Говорящий {number}</strong>}
                    <button
                      onClick={() => {
                        setSelected(s.id)
                        play(s.startMs)
                      }}
                      aria-label={'Слушать с ' + timestamp(s.startMs)}
                    >
                      <Play size={13} />
                      {timestamp(s.startMs)}
                    </button>
                  </div>
                  <textarea
                    aria-label={'Реплика ' + (i + 1)}
                    rows={1}
                    maxLength={10000}
                    value={texts[i]}
                    onChange={(event) => {
                      const value = event.currentTarget.value
                      setTexts((current) =>
                        current.map((text, index) => (index === i ? value : text)),
                      )
                    }}
                  />
                </div>
              </article>
            )
          })}
        </div>
      </main>
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}
      <Player
        doc={initial}
        audio={audio}
        play={play}
        error={mediaError}
        onError={() => setMediaError('Демозвук недоступен. Текст можно редактировать.')}
        duration={duration}
        onDuration={setDuration}
      />
    </>
  )
}
