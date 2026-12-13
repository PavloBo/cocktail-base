import { randomBytes } from 'node:crypto'
import { defineConfig, devices } from '@playwright/test'

/**
 * E2E-сценарии (SPEC §12): свой стенд — бэкенд на отдельной базе `drink_e2e`
 * (backend/scripts/e2e_server.py пересоздаёт её с сидом) и Vite на соседнем порту.
 * Рабочие серверы разработки (8000/5173) и их база не задействуются.
 * Письма уходят в MailHog из docker compose — он должен быть запущен.
 */
const API_PORT = 8001
const WEB_PORT = 5174
export const WEB_URL = `http://localhost:${WEB_PORT}`

// Администратор стенда: пароль новый на каждый запуск (воркеры наследуют окружение).
process.env.E2E_ADMIN_EMAIL ??= 'admin@e2e.test'
process.env.E2E_ADMIN_PASSWORD ??= randomBytes(18).toString('base64url')

const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python'

export default defineConfig({
  testDir: './e2e',
  // Одна база и общие лимиты попыток на стенде — сценарии идут по очереди.
  workers: 1,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list']],
  timeout: 30_000,
  expect: { timeout: 7_000 },
  use: {
    baseURL: WEB_URL,
    locale: 'ru-RU',
    trace: 'retain-on-failure',
    // Локально — установленный Microsoft Edge (без скачивания браузера);
    // E2E_CHANNEL=chromium — встроенный Chromium Playwright.
    ...devices['Desktop Chrome'],
    channel: process.env.E2E_CHANNEL ?? 'msedge',
  },
  webServer: [
    {
      command: `${python} scripts/e2e_server.py`,
      cwd: '../backend',
      url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
      env: {
        E2E_PORT: String(API_PORT),
        E2E_FRONTEND_URL: WEB_URL,
        E2E_ADMIN_EMAIL: process.env.E2E_ADMIN_EMAIL,
        E2E_ADMIN_PASSWORD: process.env.E2E_ADMIN_PASSWORD,
      },
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      // --bypass-lock: стенд живёт рядом с обычным dev-сервером (5173).
      command: `npx vite --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: WEB_URL,
      env: { API_PROXY_TARGET: `http://127.0.0.1:${API_PORT}` },
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
})
