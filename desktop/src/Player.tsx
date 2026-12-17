import { useState, type RefObject } from 'react'
import { Pause, Play, SkipBack, SkipForward, Volume2, VolumeX } from 'lucide-react'
import { Button } from './shared/ui/Controls'
import styles from './Player.module.css'
import type { Transcript } from '../shared/desktop'

export function timestamp(ms: number) {
  const seconds = Math.floor(ms / 1000)
  return [Math.floor(seconds / 60), seconds % 60]
    .map((value) => String(value).padStart(2, '0'))
    .join(':')
}

interface Props {
  media: string
  doc: Transcript
  audio: RefObject<HTMLAudioElement | null>
  play: (ms: number) => void
  error: string
  onError: () => void
  duration: number
  onDuration: (duration: number) => void
}

export function Player({ media, doc, audio, play, error, onError, duration, onDuration }: Props) {
  const [position, setPosition] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [muted, setMuted] = useState(false)
  const [volume, setVolume] = useState(1)
  const previous = doc.segments.findLast((s) => s.startMs < position - 300)
  const next = doc.segments.find((s) => s.startMs > position)
  return (
    <footer className={styles.player} aria-label="Проигрыватель">
      <audio
        ref={audio}
        preload="auto"
        aria-label={doc.title}
        src={media}
        onDurationChange={(e) => {
          if (Number.isFinite(e.currentTarget.duration)) onDuration(e.currentTarget.duration * 1000)
        }}
        onTimeUpdate={(e) => setPosition(e.currentTarget.currentTime * 1000)}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onVolumeChange={(e) => {
          setVolume(e.currentTarget.volume)
          setMuted(e.currentTarget.muted)
        }}
        onError={onError}
      />
      {error && <p role="alert">{error}</p>}
      <div className={styles.track}>
        <svg viewBox="0 0 720 46" preserveAspectRatio="none" aria-hidden="true">
          {/* Diagram of the three synthetic tones and pauses, not a decoded waveform. */}
          {doc.demo ? (
            Array.from({ length: 180 }, (_, i) => {
              const time = (i / 180) * duration
              const segment = doc.segments.find((s) => s.startMs <= time && time < s.endMs)
              const amplitude = segment
                ? 5 + Math.abs(Math.sin(i * 0.72) * Math.cos(i * 0.17)) * 16
                : 1
              return (
                <path
                  key={i}
                  d={'M' + (i * 4 + 1) + ' ' + (23 - amplitude) + 'v' + 2 * amplitude}
                  stroke={time < position ? 'var(--ac)' : 'var(--muted)'}
                  opacity={time < position ? 1 : 0.6}
                  strokeWidth="2"
                  strokeLinecap="round"
                />
              )
            })
          ) : (
            <path stroke="var(--muted)" strokeWidth="3" d="M0 23h720" />
          )}
          <path
            stroke="var(--b)"
            strokeWidth="2"
            d={'M' + (duration ? (position / duration) * 720 : 0) + ' 0v46'}
          />
        </svg>
        <input
          type="range"
          min={0}
          max={duration}
          step={10}
          value={position}
          disabled={!duration}
          aria-label="Позиция воспроизведения"
          aria-valuetext={timestamp(position)}
          onChange={(e) => {
            if (audio.current) {
              audio.current.currentTime = e.target.valueAsNumber / 1000
              setPosition(e.target.valueAsNumber)
            }
          }}
        />
      </div>
      <div className={styles.controls}>
        <div className={styles.time}>
          <strong>{timestamp(position)}</strong> / {timestamp(duration)}
        </div>
        <div>
          <Button
            icon={SkipBack}
            label="Предыдущая реплика"
            compact
            onClick={() => play(previous?.startMs ?? 0)}
          />
          <Button
            icon={playing ? Pause : Play}
            label={playing ? 'Пауза' : 'Воспроизвести'}
            compact
            className={styles.play}
            onClick={() => {
              const el = audio.current
              if (el) {
                if (playing) el.pause()
                else play(el.ended ? 0 : el.currentTime * 1000)
              }
            }}
          />
          <Button
            icon={SkipForward}
            label="Следующая реплика"
            compact
            disabled={!next}
            onClick={() => next && play(next.startMs)}
          />
        </div>
        <div className={styles.volume}>
          <Button
            icon={muted || !volume ? VolumeX : Volume2}
            label={muted ? 'Включить звук' : 'Выключить звук'}
            compact
            onClick={() => {
              if (audio.current) audio.current.muted = !audio.current.muted
            }}
          />
          <input
            type="range"
            aria-label="Громкость"
            min={0}
            max={1}
            step={0.01}
            value={muted ? 0 : volume}
            onChange={(e) => {
              if (audio.current) {
                audio.current.volume = e.target.valueAsNumber
                audio.current.muted = false
              }
            }}
          />
        </div>
      </div>
    </footer>
  )
}
