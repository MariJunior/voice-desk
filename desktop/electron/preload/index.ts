import { contextBridge } from 'electron'
import type { DesktopInfo } from '../../shared/desktop'

contextBridge.exposeInMainWorld('voiceDesk', {
  platform: process.platform,
} satisfies DesktopInfo)
