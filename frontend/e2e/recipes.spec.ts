import { confirmAge, expect, signUp, test } from './fixtures'

test('свой рецепт виден владельцу и скрыт от остальных', async ({ page, browser }) => {
  await confirmAge(page)
  await signUp(page)
  await page.goto('/ru/my-recipes/new')
  await page.getByLabel('Название').fill('Садовый физз')
  await page.getByLabel('Ингредиент 1').fill('Лай')
  await page.getByRole('button', { name: 'Лайм', exact: true }).click()
  await page.getByLabel('Количество для ингредиента 1').fill('20')
  await page.getByLabel('Шаг 1').fill('Смешать со льдом.')
  await page.getByRole('button', { name: 'Создать рецепт' }).click()

  await expect(page.getByRole('heading', { level: 1, name: 'Садовый физз' })).toBeVisible()
  await expect(page.getByText('Мой рецепт')).toBeVisible()
  const recipeUrl = page.url()
  expect(recipeUrl).toMatch(/\/ru\/cocktails\/[a-z0-9-]+--u\d+$/)

  await page.goto('/ru/my-recipes')
  await expect(page.getByRole('link', { name: 'Садовый физз', exact: true })).toBeVisible()

  // Гость (новый браузерный контекст) по той же ссылке получает «не найдено».
  const guest = await browser.newPage()
  await guest.goto(recipeUrl)
  await expect(guest.getByRole('heading', { level: 1, name: 'Садовый физз' })).toHaveCount(0)
  await expect(guest.getByRole('heading', { level: 1 })).toBeVisible()
  await guest.close()
})
