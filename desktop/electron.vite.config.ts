import { resolve } from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'electron-vite'

const file = (path: string) => resolve(import.meta.dirname, path)
export default defineConfig({
  main: { build: { rollupOptions: { input: file('electron/main/index.ts') } } },
  preload: {
    build: {
      rollupOptions: {
        input: file('electron/preload/index.ts'),
        output: { format: 'cjs', entryFileNames: 'index.cjs' },
      },
    },
  },
  renderer: {
    root: file('src'),
    server: { host: '127.0.0.1' },
    plugins: [
      react(),
      {
        name: 'production-csp',
        apply: 'build',
        transformIndexHtml: () => [
          {
            tag: 'meta',
            injectTo: 'head-prepend',
            attrs: {
              'http-equiv': 'Content-Security-Policy',
              content:
                "default-src 'self'; base-uri 'none'; object-src 'none'; frame-src 'none'; connect-src 'none'; media-src voice-media:; img-src 'self' data:",
            },
          },
        ],
      },
    ],
    build: { rollupOptions: { input: file('src/index.html') } },
  },
})
