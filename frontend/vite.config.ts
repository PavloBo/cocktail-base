import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { configDefaults, defineConfig } from 'vitest/config'

// E2E-стенд (playwright.config.ts) поднимает свой бэкенд на другом порту.
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://localhost:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      // xfwd: бэкенд видит адрес клиента, а не прокси (лимиты попыток — на каждого).
      '/api': { target: apiTarget, xfwd: true },
      // Фото, загруженные в админке.
      '/media': { target: apiTarget },
    },
  },
  build: {
    rolldownOptions: {
      output: {
        // Библиотеки — отдельным чанком: меняются реже кода, кешируются между релизами,
        // и основной чанк не растёт до предупреждения Vite (500 КБ) с каждым этапом.
        advancedChunks: {
          groups: [
            {
              name: 'vendor',
              test: /node_modules[\\/](react|react-dom|react-router|scheduler|@tanstack|i18next|react-i18next)[\\/]/,
            },
          ],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    // Сценарии Playwright (e2e/) запускает сам Playwright, не Vitest.
    exclude: [...configDefaults.exclude, 'e2e/**'],
  },
})
