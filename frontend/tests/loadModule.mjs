import { createServer } from 'vite'
import { after } from 'node:test'

let serverPromise

export async function loadModule(path) {
  serverPromise ??= createServer({
    configFile: false,
    server: {
      middlewareMode: true,
      hmr: false,
      watch: null,
    },
    appType: 'custom',
  })

  const server = await serverPromise

  return server.ssrLoadModule(path)
}

after(async () => {
  if (serverPromise) {
    const server = await serverPromise
    await server.close()
  }
})
