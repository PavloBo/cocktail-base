import { accessibilityViolations, confirmAge, expect, signIn, signUp, test } from './fixtures'

const PAGES = [
  '/ru',
  '/ru/cocktails',
  '/ru/cocktails/mojito',
  '/ru/ingredients',
  '/ru/ingredients/lime',
  '/ru/bar',
  '/ru/login',
  '/ru/register',
  '/ru/about',
  '/ru/no-such-page',
  '/uk',
  '/en/cocktails/mojito',
]

for (const scheme of ['light', 'dark'] as const) {
  test.describe(`доступность (axe, WCAG AA), тема ${scheme}`, () => {
    test.use({ colorScheme: scheme })
    test.beforeEach(async ({ page }) => confirmAge(page))

    for (const path of PAGES) {
      test(path, async ({ page }) => {
        await page.goto(path)
        await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
        await page.waitForLoadState('networkidle')
        expect(await accessibilityViolations(page)).toEqual([])
      })
    }
  })
}

test.describe('доступность страниц вошедшего и админки', () => {
  test.beforeEach(async ({ page }) => confirmAge(page))

  test('страницы пользователя', async ({ page }) => {
    await signUp(page)
    for (const path of [
      '/ru/profile',
      '/ru/favorites',
      '/ru/shopping-list',
      '/ru/my-recipes/new',
    ]) {
      await page.goto(path)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      expect(await accessibilityViolations(page), path).toEqual([])
    }
  })

  test('админка', async ({ page }) => {
    await signIn(page, process.env.E2E_ADMIN_EMAIL!, process.env.E2E_ADMIN_PASSWORD!)
    for (const path of ['/ru/admin', '/ru/admin/cocktails/new', '/ru/admin/analytics']) {
      await page.goto(path)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      expect(await accessibilityViolations(page), path).toEqual([])
    }
  })
})

test('модалка 18+: axe, фокус внутри, Esc закрывает без ответа', async ({ page }) => {
  await page.goto('/ru/cocktails/negroni')
  const dialog = page.getByRole('dialog', { name: 'Вам есть 18 лет?' })
  await expect(dialog).toBeVisible()
  expect(await accessibilityViolations(page)).toEqual([])
  await expect(dialog.getByRole('button', { name: 'Да, мне есть 18' })).toBeFocused()
  for (let i = 0; i < 4; i += 1) {
    await page.keyboard.press('Tab')
    expect(await dialog.evaluate((node) => node.contains(document.activeElement))).toBe(true)
  }
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Алкогольный контент скрыт' })).toBeVisible()
})

test('мобильная ширина 360px: без горизонтальной прокрутки', async ({ page }) => {
  await confirmAge(page)
  await page.setViewportSize({ width: 360, height: 740 })
  for (const path of ['/ru', '/ru/cocktails', '/ru/cocktails/mojito', '/ru/bar']) {
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    expect(overflow, path).toBeLessThanOrEqual(0)
  }
})

test('клавиатура: пропуск к содержимому и видимый фокус', async ({ page }) => {
  await page.goto('/ru/cocktails')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', { name: 'Перейти к содержимому' })
  await expect(skip).toBeFocused()
  await expect(skip).toBeVisible()
  await page.keyboard.press('Enter')
  // Ссылка переводит фокус на само содержимое…
  await expect(page.locator('main#main')).toBeFocused()
  // …и следующий Tab — на первый элемент внутри него, с нашим контуром фокуса
  // (2px акцентного цвета из index.css, а не стандартный контур браузера).
  await page.keyboard.press('Tab')
  const focus = await page.evaluate(() => {
    const element = document.activeElement as HTMLElement
    const style = getComputedStyle(element)
    return {
      inMain: element.closest('main') !== null,
      width: style.outlineWidth,
      style: style.outlineStyle,
    }
  })
  expect(focus).toEqual({ inMain: true, width: '2px', style: 'solid' })
})
