import { expect, signIn, signUp, test } from './fixtures'

test('админка: обычному пользователю — 404 и нет ссылки', async ({ page }) => {
  await signUp(page)
  await page.goto('/ru')
  await expect(page.getByRole('link', { name: 'Избранное' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Админка' })).toHaveCount(0)
  await page.goto('/ru/admin')
  await expect(page.getByRole('heading', { level: 1, name: 'Страница не найдена' })).toBeVisible()
  const api = await page.request.get('/api/v1/admin/users')
  expect(api.status()).toBe(403)
})

test('админка: администратор видит разделы и статистику', async ({ page }) => {
  await signIn(page, process.env.E2E_ADMIN_EMAIL!, process.env.E2E_ADMIN_PASSWORD!)
  await page.goto('/ru')
  await page.getByRole('link', { name: 'Админка' }).click()
  await expect(page).toHaveURL(/\/ru\/admin/)
  await page.getByRole('link', { name: 'Статистика' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Статистика' })).toBeVisible()
})
