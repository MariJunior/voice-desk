import { app, BrowserWindow, session, ipcMain, protocol, net } from 'electron'
import { join } from 'node:path'
import { mkdir } from 'node:fs/promises'
import { pathToFileURL } from 'node:url'
import { startEditor } from './python'
import type { Edit } from '../../shared/desktop'

protocol.registerSchemesAsPrivileged([
  {
    scheme: 'voice-media',
    privileges: { standard: true, secure: true, stream: true },
  },
])

function validEdit(edit: Edit) {
  return (
    typeof edit?.id === 'string' &&
    /^[a-f0-9]{64}$/.test(edit.id) &&
    Number.isSafeInteger(edit.revision) &&
    edit.revision >= 0 &&
    Array.isArray(edit.texts) &&
    edit.texts.length === 3 &&
    edit.texts.every((t) => typeof t === 'string' && t.length <= 10000)
  )
}

async function openWindow() {
  const window = new BrowserWindow({
    title: 'Voice Desk Studio',
    width: 1160,
    height: 760,
    minWidth: 960,
    minHeight: 640,
    backgroundColor: '#111119',
    autoHideMenuBar: true,
    webPreferences: {
      preload: join(import.meta.dirname, '../preload/index.cjs'),
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
    },
  })
  const profile = app.commandLine.hasSwitch('user-data-dir')
    ? app.getPath('userData')
    : join(app.getPath('temp'), 'voice-desk-studio-demo')
  await mkdir(profile, { recursive: true })
  const editor = startEditor(app.getAppPath(), profile)
  app.once('before-quit', editor.stop)
  const audio = pathToFileURL(join(profile, 'demo-v1', 'incoming', 'Три ноты.wav'))
  protocol.handle('voice-media', (request) => {
    if (request.url !== 'voice-media://demo/audio' || request.method !== 'GET')
      return new Response(null, { status: 404 })
    return net.fetch(audio.href, { headers: request.headers })
  })
  ipcMain.handle('document:open', (event) => {
    if (event.senderFrame !== window.webContents.mainFrame) throw new Error('invalid')
    return editor.request('open')
  })
  ipcMain.handle('document:save', (event, edit: Edit) => {
    if (event.senderFrame !== window.webContents.mainFrame || !validEdit(edit))
      throw new Error('invalid')
    return editor.request('save', { id: edit.id, revision: edit.revision, texts: edit.texts })
  })
  window.removeMenu()
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  window.webContents.on('will-navigate', (event) => event.preventDefault())
  const devUrl = import.meta.env.DEV && process.env.ELECTRON_RENDERER_URL
  if (devUrl) {
    const url = new URL(devUrl)
    if (url.protocol !== 'http:' || !['127.0.0.1', 'localhost'].includes(url.hostname)) {
      throw new Error('Expected local development server')
    }
    await window.loadURL(url.href)
  } else {
    await window.loadFile(join(import.meta.dirname, '../renderer/index.html'))
  }
}

app
  .whenReady()
  .then(async () => {
    session.defaultSession.setPermissionRequestHandler((_contents, _permission, respond) =>
      respond(false),
    )
    session.defaultSession.setPermissionCheckHandler(() => false)
    await openWindow()
  })
  .catch((error) => {
    console.error(error)
    app.exit(1)
  })
app.on('window-all-closed', () => app.quit())
