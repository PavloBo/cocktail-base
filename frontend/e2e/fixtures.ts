import { randomInt } from 'node:crypto'
import { test as base, expect, type APIRequestContext, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

export { expect }

const MAILHOG = 'http://localhost:8025'
// Тестовые учётные данные стенда: база пересоздаётся при каждом запуске.
export const PASSWORD = 'e2e-Pass-1234'

/**
 * Каждый сценарий — со своего «адреса» (X-Forwarded-For; Vite-прокси добавляет
 * себя справа, бэкенд верит только loopback): лимиты попыток входа и регистрации
 * считаются по адресу и не копятся между сценариями.
 */
export const test = base.extend({
  context: async ({ context }, provide) => {
    const ip = `10.${randomInt(256)}.${randomInt(256)}.${randomInt(1, 255)}`
    await context.setExtraHTTPHeaders({ 'X-Forwarded-For': ip })
    await provide(context)
  },
})

let counter = 0
export function uniqueEmail(prefix = 'user'): string {
  counter += 1
  return `${prefix}-${Date.now()}-${counter}@e2e.test`
}

async function csrf(request: APIRequestContext): Promise<string> {
  const response = await request.get('/api/v1/auth/csrf')
  expect(response.ok()).toBeTruthy()
  return ((await response.json()) as { csrf_token: string }).csrf_token
}

/** Ссылка из последнего письма на адрес (MailHog). */
export async function mailLink(email: string, path: string): Promise<string> {
  let link: string | undefined
  await expect
    .poll(
      async () => {
        const response = await fetch(
          `${MAILHOG}/api/v2/search?kind=to&query=${encodeURIComponent(email)}`,
        )
        const data = (await response.json()) as {
          items: { Content: { Body: string; Headers: Record<string, string[]> } }[]
        }
        const content = data.items[0]?.Content
        const encoding = content?.Headers['Content-Transfer-Encoding']?.[0]
        // Письмо в UTF-8 приходит в base64 (бывает и quoted-printable).
        const body = !content
          ? ''
          : encoding === 'base64'
            ? Buffer.from(content.Body, 'base64').toString('utf-8')
            : content.Body.replace(/=\r?\n/g, '').replace(/=3D/g, '=')
        link = body.match(new RegExp(`https?://[^\\s"<>]*${path}\\?token=[^\\s"<>]+`))?.[0]
        return link
      },
      { message: `письмо на ${email}`, timeout: 15_000 },
    )
    .toBeTruthy()
  return link!
}

/** Зарегистрировать и подтвердить пользователя через API — сессия в контексте страницы. */
export async function signUp(page: Page, email = uniqueEmail()): Promise<string> {
  const request = page.request
  const register = await request.post('/api/v1/auth/register', {
    headers: { 'X-CSRF-Token': await csrf(request) },
    data: { email, password: PASSWORD, locale: 'ru' },
  })
  expect(register.status()).toBe(202)
  const token = new URL(await mailLink(email, '/ru/verify-email')).searchParams.get('token')
  const verify = await request.post('/api/v1/auth/verify-email', {
    headers: { 'X-CSRF-Token': await csrf(request) },
    data: { token },
  })
  expect(verify.status()).toBe(200)
  return email
}

export async function signIn(page: Page, email: string, password: string): Promise<void> {
  const request = page.request
  const response = await request.post('/api/v1/auth/login', {
    headers: { 'X-CSRF-Token': await csrf(request) },
    data: { email, password },
  })
  expect(response.status()).toBe(200)
}

/** Подтвердить 18+ на устройстве до открытия страницы (как после ответа «Да»). */
export async function confirmAge(page: Page): Promise<void> {
  await page.addInitScript(() => localStorage.setItem('drink.ageGate', 'confirmed'))
}

/** Нарушения доступности уровня serious/critical (axe, WCAG 2.1 A/AA). */
export async function accessibilityViolations(page: Page): Promise<string[]> {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  // Нарушения помельче не валят прогон, но видны в выводе.
  for (const violation of results.violations) {
    if (violation.impact === 'minor' || violation.impact === 'moderate') {
      console.warn(`axe ${violation.impact} ${page.url()}: ${violation.id} — ${violation.help}`)
    }
  }
  return results.violations
    .filter((violation) => violation.impact === 'serious' || violation.impact === 'critical')
    .map(
      (violation) =>
        `${violation.id}: ${violation.help} — ${violation.nodes.map((node) => node.target.join(' ')).join('; ')}`,
    )
}
