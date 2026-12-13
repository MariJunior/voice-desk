import { readFileSync, writeFileSync } from 'node:fs'
import { windowPlacement } from './bounds'
import { app, screen, BrowserWindow, session, ipcMain, protocol, net } from 'electron'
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
  const statePath = join(app.getPath('userData'), 'window.json')
  let state: { bounds?: Electron.Rectangle; maximized?: boolean } | undefined
  try {
    state = JSON.parse(readFileSync(statePath, 'utf8'))
  } catch {
    /* First launch or invalid preferences. */
  }
  const position = (bounds?: Electron.Rectangle) =>
    windowPlacement(
      bounds ?? null,
      screen.getPrimaryDisplay().workArea,
      screen.getAllDisplays().map((d) => d.workArea),
    )
  const window = new BrowserWindow({
    title: 'Voice Desk Studio',
    ...position(state?.bounds),
    show: false,
    backgroundColor: '#111119',
    autoHideMenuBar: true,
    webPreferences: {
      preload: join(import.meta.dirname, '../preload/index.cjs'),
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
    },
  })
  // Native frame metrics settle after menu removal. Compensate for fractional
  // DPI rounding so restoring the same rectangle repeatedly does not grow it.
  function place(target: Electron.Rectangle) {
    const { x, y, width, height } = target
    window.setBounds({ x, y, width, height })
    const actual = window.getBounds()
    if (actual.width !== width || actual.height !== height) {
      window.setBounds({
        x,
        y,
        width: 2 * width - actual.width,
        height: 2 * height - actual.height,
      })
    }
  }
  window.once('ready-to-show', () => {
    place(position(state?.bounds))
    if (state?.maximized === true) window.maximize()
    window.show()
  })
  const relocate = () => {
    if (window.isDestroyed() || window.isMaximized() || window.isMinimized()) return
    const { x, y, width, height, minHeight, minWidth } = position(window.getBounds())
    window.setMinimumSize(minWidth, minHeight)
    place({ x, y, width, height })
  }
  screen.on('display-removed', relocate)
  screen.on('display-metrics-changed', relocate)
  window.on('close', () => {
    try {
      writeFileSync(
        statePath,
        JSON.stringify({ bounds: window.getNormalBounds(), maximized: window.isMaximized() }),
      )
    } catch {
      console.warn('Could not save window position')
    }
  })
  window.once('closed', () => {
    screen.off('display-removed', relocate)
    screen.off('display-metrics-changed', relocate)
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
