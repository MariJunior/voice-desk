export interface Segment {
  id: string
  startMs: number
  endMs: number
  text: string
  speaker?: string
}
export interface Card {
  id: string
  title: string
  date: number
  folder: string
  audio: boolean
  candidate: boolean
  speakers: number
  model: string | null
  language: string | null
  durationMs: number
  estimated: boolean
  archived?: boolean
  summary: boolean
  revision: number
}
export interface Catalog {
  items: Card[]
  errors: number
}
export interface Transcript extends Partial<Card> {
  demo?: boolean
  mediaUrl?: string
  id: string
  revision: number
  title: string
  segments: Segment[]
}
export interface Edit {
  id: string
  revision: number
  texts: string[]
}

export interface DesktopInfo {
  readonly platform: string
  list: () => Promise<Catalog | null>
  link: (id: string) => Promise<boolean>
  open: (id?: string) => Promise<Transcript>
  save: (edit: Edit) => Promise<{ revision: number }>
}
