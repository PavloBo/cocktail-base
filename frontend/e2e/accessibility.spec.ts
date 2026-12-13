import { accessibilityViolations, confirmAge, expect, test } from './fixtures'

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
  await page.keyboard.press('Tab')
  const outline = await page.evaluate(() => {
    const element = document.activeElement as HTMLElement
    return getComputedStyle(element).outlineStyle
  })
  expect(outline).not.toBe('none')
})
