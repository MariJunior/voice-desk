import { contextBridge, ipcRenderer } from 'electron'
import type { DesktopInfo } from '../../shared/desktop'

contextBridge.exposeInMainWorld('voiceDesk', {
  platform: process.platform,
  open: (id) => ipcRenderer.invoke('document:open', id),
  list: () => ipcRenderer.invoke('library:list'),
  link: (id) => ipcRenderer.invoke('document:link', id),
  save: (edit) => ipcRenderer.invoke('document:save', edit),
} satisfies DesktopInfo)
