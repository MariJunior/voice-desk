import { Library } from './Library'
import type { Catalog } from '../shared/desktop'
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
  if (message.includes('invalidSource')) return 'Не удалось прочитать расшифровку.'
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

  const [catalog, setCatalog] = useState<Catalog>()
  const [busy, setBusy] = useState(false)
  const [recent, setRecent] = useState<string[]>(() => {
    try {
      const ids = JSON.parse(localStorage.getItem('recent') || '[]')
      return Array.isArray(ids) ? ids : []
    } catch {
      return []
    }
  })
  const dirtyRef = useRef(false)
  const version = useRef(0)
  const opening = useRef(false)
  const [links, setLinks] = useState(0)
  async function open(id?: string) {
    if (opening.current || !window.voiceDesk) return
    if (
      dirtyRef.current &&
      !window.confirm('Открыть другую запись и потерять несохранённые правки?')
    )
      return
    opening.current = true
    setBusy(true)
    setError('')
    try {
      const result = await window.voiceDesk.open(id)
      dirtyRef.current = false
      setDoc(result)
      if (id) {
        const ids = [id, ...recent.filter((item) => item !== id)].slice(0, 5)
        setRecent(ids)
        localStorage.setItem('recent', JSON.stringify(ids))
        localStorage.setItem('last', id)
      }
    } catch (err) {
      setError(explain(err))
    } finally {
      opening.current = false
      setBusy(false)
    }
  }
  function list() {
    if (opening.current) return
    if (dirtyRef.current && !window.confirm('Вернуться к списку без сохранения правок?')) return
    dirtyRef.current = false
    localStorage.removeItem('last')
    setDoc(undefined)
    setError('')
    setLinks((n) => n + 1)
  }
  useEffect(() => {
    const api = window.voiceDesk
    if (!api) return
    let active = true
    const refresh = async (first = false) => {
      const request = ++version.current
      try {
        const data = await api.list()
        if (!active || request !== version.current) return
        if (data) {
          setCatalog(data)
          const last = localStorage.getItem('last')
          if (!first || !last || !data.items.some((c) => c.id === last)) return
          const item = await api.open(last)
          if (active && request === version.current) setDoc(item)
        } else if (first) {
          const item = await api.open()
          if (active) setDoc(item)
        }
      } catch (err) {
        if (active) setError(explain(err))
      }
    }
    void refresh(links === 0)
    const update = () => void refresh()
    window.addEventListener('focus', update)
    const timer = setInterval(update, 30000)
    return () => {
      active = false
      clearInterval(timer)
      window.removeEventListener('focus', update)
    }
  }, [links])
  return (
    <div className={styles.shell} data-collapsed={collapsed}>
      <Sidebar
        collapsed={collapsed}
        toggle={() => {
          if (collapsed) localStorage.removeItem('sidebar')
          else localStorage.setItem('sidebar', 'collapsed')
          setOverride(!collapsed)
        }}
        recent={
          catalog
            ? recent.flatMap((id) => catalog.items.filter((c) => c.id === id))
            : doc
              ? [doc]
              : []
        }
        open={(id) => {
          if (catalog && id !== doc?.id) void open(id)
          else document.querySelector<HTMLElement>('main')?.focus()
        }}
        list={catalog ? list : undefined}
      />
      <div className={styles.work}>
        {error && (
          <p className={styles.error} role="status">
            {error}{' '}
            <button
              onClick={() => {
                setError('')
                setLinks((n) => (doc ? n + 1 : 0))
                if (!doc) window.location.reload()
              }}
            >
              Повторить
            </button>
          </p>
        )}
        {doc ? (
          <Editor
            key={doc.id}
            initial={doc}
            list={catalog ? list : undefined}
            dirtyRef={dirtyRef}
            busy={busy}
          />
        ) : catalog ? (
          <Library
            catalog={catalog}
            refresh={() => {
              setError('')
              setLinks((n) => n + 1)
            }}
            open={open}
            busy={busy}
          />
        ) : (
          !error && (
            <main className={styles.notice}>
              <p role="status">
                {window.voiceDesk ? 'Открываем библиотеку…' : 'Нет связи с Electron'}
              </p>
            </main>
          )
        )}
      </div>
    </div>
  )
}

function Editor({
  initial,
  list,
  dirtyRef,
  busy,
}: {
  initial: Transcript
  list?: () => void
  dirtyRef: { current: boolean }
  busy: boolean
}) {
  const [media, setMedia] = useState(initial.mediaUrl)
  async function link() {
    try {
      if (window.voiceDesk && (await window.voiceDesk.link(initial.id))) {
        const next = await window.voiceDesk.open(initial.id)
        setMedia(next.mediaUrl)
        setMediaError('')
      }
    } catch {
      setMediaError('Не удалось привязать запись. Проверьте файл и повторите выбор.')
    }
  }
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

  useEffect(() => {
    dirtyRef.current = dirty || saving
  }, [dirty, saving, dirtyRef])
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
      setMediaError('Не удалось воспроизвести запись. Текст доступен для правки.')
    }
  }

  return (
    <>
      <header className={styles.top}>
        <span>Voice Desk</span>
        <span>/</span>
        {list ? <button onClick={list}>Все расшифровки</button> : <b>Расшифровки</b>}
        <span className={styles.demo}>
          {initial.archived ? 'Архив' : initial.demo ? 'Демо' : 'Локально'}
        </span>
        <Button
          primary
          icon={Save}
          label="Сохранить"
          disabled={busy || initial.archived || saving || !dirty}
          onClick={save}
        />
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
              {initial.model || (initial.demo ? 'Демозапись' : 'Модель неизвестна')}
            </span>
            <span>{initial.language || (initial.demo ? 'Русский' : '')}</span>
            {list && !initial.archived && (
              <button onClick={link}>{media ? 'Сменить аудио' : 'Найти аудио'}</button>
            )}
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
          {initial.archived ? (
            <p>Исходник изменился или удалён. Сохранённая версия доступна для чтения.</p>
          ) : (
            !media && (
              <p role="note">
                {initial.candidate
                  ? 'В incoming есть одноимённый файл. Выберите его вручную, если это нужная запись.'
                  : 'Запись не найдена. Текст доступен для редактирования.'}
              </p>
            )
          )}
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
                      disabled={!media}
                      aria-label={'Слушать с ' + timestamp(s.startMs)}
                    >
                      <Play size={13} />
                      {timestamp(s.startMs)}
                    </button>
                  </div>
                  <textarea
                    readOnly={busy || initial.archived}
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
      {media ? (
        <Player
          key={media}
          media={media}
          doc={initial}
          audio={audio}
          play={play}
          error={mediaError}
          onError={() =>
            setMediaError('Формат недоступен или файл перемещён. Текст можно редактировать.')
          }
          duration={duration}
          onDuration={setDuration}
        />
      ) : (
        mediaError && <p role="alert">{mediaError}</p>
      )}
    </>
  )
}
