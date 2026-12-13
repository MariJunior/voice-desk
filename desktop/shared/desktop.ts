export interface Segment {
  id: string
  startMs: number
  endMs: number
  text: string
  speaker?: string
}
export interface Transcript {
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
  open: () => Promise<Transcript>
  save: (edit: Edit) => Promise<{ revision: number }>
}
