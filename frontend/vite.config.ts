/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      // xfwd: бэкенд видит адрес клиента, а не прокси (лимиты попыток — на каждого).
      '/api': { target: 'http://localhost:8000', xfwd: true },
      // Фото, загруженные в админке.
      '/media': { target: 'http://localhost:8000' },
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
  },
})
