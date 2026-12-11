import { createServer } from 'vite'
import { after } from 'node:test'
import { mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

let serverPromise
let cacheDir

async function removeTestCache() {
  if (!cacheDir) {
    return
  }

  const directory = cacheDir

  await rm(directory, {
    recursive: true,
    force: true,
    maxRetries: 5,
    retryDelay: 150,
  })

  cacheDir = undefined
}

async function createIsolatedServer() {
  cacheDir = await mkdtemp(
    join(tmpdir(), 'deepproof-vite-test-'),
  )

  try {
    return await createServer({
      configFile: false,
      cacheDir,
      optimizeDeps: {
        noDiscovery: true,
        include: [],
      },
      server: {
        middlewareMode: true,
        hmr: false,
        ws: false,
        watch: null,
      },
      appType: 'custom',
    })
  } catch (error) {
    await removeTestCache()
    throw error
  }
}

export async function loadModule(path) {
  serverPromise ??= createIsolatedServer()

  const server = await serverPromise

  return server.ssrLoadModule(path)
}

after(async () => {
  try {
    if (serverPromise) {
      const server = await serverPromise
      await server.close()
    }
  } finally {
    await removeTestCache()
  }
})
