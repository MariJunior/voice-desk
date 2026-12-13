import { contextBridge, ipcRenderer } from 'electron'
import type { DesktopInfo } from '../../shared/desktop'

contextBridge.exposeInMainWorld('voiceDesk', {
  platform: process.platform,
  open: () => ipcRenderer.invoke('document:open'),
  save: (edit) => ipcRenderer.invoke('document:save', edit),
} satisfies DesktopInfo)
