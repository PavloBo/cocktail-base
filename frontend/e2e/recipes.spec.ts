import type { Browser } from '@playwright/test'
import { confirmAge, expect, signUp, test } from './fixtures'

/** Чужой (гость или другой пользователь) по ссылке на приватный рецепт видит «не найдено». */
async function expectNotFound(browser: Browser, url: string, signedIn: boolean) {
  const context = await browser.newContext({
    extraHTTPHeaders: { 'X-Forwarded-For': signedIn ? '10.250.0.2' : '10.250.0.1' },
  })
  const page = await context.newPage()
  await page.addInitScript(() => localStorage.setItem('drink.ageGate', 'confirmed'))
  if (signedIn) await signUp(page)
  await page.goto(url)
  await expect(page.getByRole('heading', { level: 1, name: 'Страница не найдена' })).toBeVisible()
  await expect(page.getByText('Садовый физз')).toHaveCount(0)
  const slug = new URL(url).pathname.split('/').pop()
  const api = await page.request.get(`/api/v1/cocktails/${slug}?include_alcoholic=true`)
  expect(api.status()).toBe(404)
  await context.close()
}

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

  // Ни гость, ни другой вошедший пользователь рецепт не видят — ни на странице, ни в API.
  await expectNotFound(browser, recipeUrl, false)
  await expectNotFound(browser, recipeUrl, true)
})
