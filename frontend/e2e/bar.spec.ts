import { confirmAge, expect, test } from './fixtures'

test('подбор: бар гостя показывает, что можно приготовить и чего не хватает', async ({ page }) => {
  await confirmAge(page)
  await page.goto('/ru/bar')
  const search = page.getByLabel('Найти ингредиент')
  for (const name of ['Джин', 'Тоник', 'Лайм']) {
    await search.fill(name)
    await page.getByRole('button', { name, exact: true, pressed: false }).click()
  }
  await expect(page.getByText('(3 ингредиента в баре)')).toBeVisible()
  // Джин-тоник: джин, тоник, лайм и лёд (базовый) — всё есть.
  await expect(page.getByRole('link', { name: 'Джин-тоник', exact: true })).toBeVisible()
  await page.getByRole('button', { name: /^Не хватает 1/ }).click()
  await expect(page).toHaveURL(/missing=1|group=1/)

  // Бар гостя живёт в браузере: после перезагрузки на месте.
  await page.reload()
  await expect(page.getByText('(3 ингредиента в баре)')).toBeVisible()
})
