import { svelte } from '@sveltejs/vite-plugin-svelte'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  // For development only: plays the part of the reverse proxy that signs people in.
  const env = loadEnv(mode, '..', 'LALAB_')
  const headers = {
    'X-authentik-username': 'dev',
    'X-LaLab-Proxy-Secret': env.LALAB_PROXY_SECRET ?? '',
  }
  return {
    plugins: [svelte()],
    // The page forbids embedded data in its content security policy.
    build: { assetsInlineLimit: 0, modulePreload: { polyfill: false } },
    server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', headers } } },
    test: { include: ['src/**/*.test.ts'] },
  }
})
