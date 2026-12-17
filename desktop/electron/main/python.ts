import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { join } from 'node:path'

interface Pending {
  resolve: (result: unknown) => void
  reject: (error: Error) => void
  timer: NodeJS.Timeout
}

export function startEditor(desktop: string, profile: string, root?: string) {
  const args = root
    ? ['-m', 'editor', root]
    : [join(desktop, 'tests', 'fixtures', 'demo_api.py'), profile]
  const child = spawn(process.env.VOICE_DESK_PYTHON || 'python', ['-B', '-X', 'utf8', ...args], {
    cwd: join(desktop, '../src/voice_desk'),
    windowsHide: true,
    stdio: 'pipe',
  })
  const pending = new Map<number, Pending>()
  let sequence = 0
  let closed = false
  function stop() {
    closed = true
    for (const task of pending.values()) {
      clearTimeout(task.timer)
      task.reject(new Error('offline'))
    }
    pending.clear()
    if (child.exitCode === null && !child.killed) child.kill()
  }
  child.once('error', stop)
  child.once('close', stop)
  child.stdin.on('error', stop)
  child.stderr.on('data', (data) => console.error(data.toString()))
  createInterface({ input: child.stdout }).on('line', (line) => {
    try {
      const reply = JSON.parse(line)
      const task = pending.get(reply.id)
      if (!task) return
      pending.delete(reply.id)
      clearTimeout(task.timer)
      if (reply.error) task.reject(new Error(reply.error))
      else task.resolve(reply.result)
    } catch {
      stop()
    }
  })

  function call(method: string, params: unknown = {}) {
    return new Promise<unknown>((resolve, reject) => {
      if (closed) return reject(new Error('offline'))
      const id = ++sequence
      const message = JSON.stringify({ id, method, params })
      const timer = setTimeout(() => {
        pending.delete(id)
        reject(new Error('timeout'))
      }, 10000)
      pending.set(id, { resolve, reject, timer })
      child.stdin.write(message + '\n')
    })
  }
  const ready = call('hello', { version: 1 }).then((result) => {
    if ((result as { version: number })?.version !== 1) stop()
  }, stop)
  return {
    stop,
    async request(method: 'open' | 'save' | 'list' | 'link', params?: unknown) {
      await ready
      return call(method, params)
    },
  }
}
