import { useState } from 'react'
import { RefreshCw, AudioLines, Link2Off, FileText } from 'lucide-react'
import type { Catalog } from '../shared/desktop'
import { Button } from './shared/ui/Controls'
import { timestamp } from './Player'
import styles from './Library.module.css'

export function Library({
  catalog,
  refresh,
  open,
  busy,
}: {
  catalog: Catalog
  refresh: () => void
  open: (id: string) => void
  busy: boolean
}) {
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState('date')
  const [model, setModel] = useState('')
  const [filter, setFilter] = useState('')
  const cards = catalog.items
    .filter(
      (c) =>
        c.title.toLowerCase().includes(query.trim().toLowerCase()) &&
        (!model || c.model === model) &&
        (!filter ||
          (
            {
              summary: c.summary,
              plain: !c.summary,
              voices: c.speakers > 0,
              solo: !c.speakers,
              edited: c.revision > 0,
              original: !c.revision,
              missing: !c.audio,
              archive: c.archived,
            } as Record<string, boolean | undefined>
          )[filter]),
    )
    .sort((a, b) =>
      sort === 'title'
        ? a.title.localeCompare(b.title, 'ru')
        : sort === 'duration'
          ? b.durationMs - a.durationMs
          : b.date - a.date,
    )
  return (
    <main className={styles.library} tabIndex={-1}>
      <header>
        <h1>Расшифровки</h1>
        <span>
          {cards.length} из {catalog.items.length}
        </span>
        <Button icon={RefreshCw} label="Обновить" disabled={busy} onClick={refresh} />
      </header>
      <div className={styles.filters}>
        <input
          type="search"
          aria-label="Поиск по названию"
          placeholder="Поиск по названию"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <select aria-label="Модель" value={model} onChange={(e) => setModel(e.target.value)}>
          <option value="">Все модели</option>
          {[...new Set(catalog.items.map((c) => c.model))].map(
            (m) => m && <option key={m}>{m}</option>,
          )}
        </select>
        <select aria-label="Фильтр" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">Все записи</option>
          <option value="summary">С итогами</option>
          <option value="plain">Без итогов</option>
          <option value="voices">С говорящими</option>
          <option value="solo">Без разметки голосов</option>
          <option value="edited">С правками</option>
          <option value="original">Без правок</option>
          <option value="missing">Нет аудио</option>
          <option value="archive">Архив</option>
        </select>
        <select aria-label="Сортировка" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="date">Сначала новые</option>
          <option value="title">По названию</option>
          <option value="duration">Сначала длинные</option>
        </select>
      </div>
      {catalog.errors > 0 && (
        <p role="alert">
          Не удалось прочитать файлов — {catalog.errors}. Проверьте transcript.json в папках
          результатов.
        </p>
      )}
      {!cards.length && (
        <p>
          {catalog.items.length
            ? 'Нет совпадений. Измените условия поиска.'
            : 'Готовых расшифровок пока нет.'}
        </p>
      )}
      {cards.map((c) => (
        <button
          className={styles.card}
          key={c.id}
          onClick={() => open(c.id)}
          disabled={busy}
          title={c.folder}
        >
          {c.archived ? <FileText /> : c.audio ? <AudioLines /> : <Link2Off />}
          <span>
            <strong>{c.title}</strong>
            <small>
              {[
                new Date(c.date * 1000).toLocaleString('ru-RU', {
                  dateStyle: 'short',
                  timeStyle: 'short',
                }),
                c.model,
                c.language,
                c.speakers ? 'Говорящих — ' + c.speakers : null,
                c.summary ? 'Есть итоги' : null,
                c.revision ? 'С правками' : null,
              ]
                .filter(Boolean)
                .join(' · ')}
            </small>
          </span>
          {c.archived ? <em>Архив</em> : !c.audio && <em>Нет аудио</em>}
          <time>
            {c.estimated ? '≈ ' : ''}
            {timestamp(c.durationMs)}
          </time>
        </button>
      ))}
    </main>
  )
}
