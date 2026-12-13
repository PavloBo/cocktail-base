import { confirmAge, expect, signUp, test } from './fixtures'

test('список покупок: недостающее из карточки, «куплено» переносит в бар', async ({ page }) => {
  await confirmAge(page)
  await signUp(page)
  await page.goto('/ru/cocktails/virgin-mojito')
  await page.getByRole('button', { name: 'Недостающее — в список покупок' }).click()
  await page.getByRole('link', { name: 'Открыть список' }).click()

  await expect(page).toHaveURL(/\/ru\/shopping-list$/)
  await expect(page.getByText('Мята', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Куплено: «Мята» — добавить в бар' }).click()
  await expect(page.getByText('Мята', { exact: true })).toHaveCount(0)

  // Бар вошедшего — на сервере: мята там и после перезагрузки.
  await page.goto('/ru/bar')
  await expect(page.getByText('(1 ингредиент в баре)')).toBeVisible()
  await page.reload()
  await expect(page.getByText('(1 ингредиент в баре)')).toBeVisible()
})
