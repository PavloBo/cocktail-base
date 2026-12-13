import { confirmAge, expect, test } from './fixtures'

test.describe('каталог: поиск и фильтры', () => {
  test.beforeEach(async ({ page }) => confirmAge(page))

  test('поиск по названию с опечаткой и фильтр — в адресе страницы', async ({ page }) => {
    await page.goto('/ru/cocktails')
    await expect(page.getByRole('link', { name: 'Негрони', exact: true })).toBeVisible()

    await page.getByLabel('Название').fill('маргарта')
    await expect(page).toHaveURL(/q=/)
    await expect(page.getByRole('link', { name: 'Маргарита', exact: true })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Негрони', exact: true })).toHaveCount(0)

    await page.getByLabel('Название').fill('')
    await page.locator('label', { hasText: 'Горький' }).click()
    await expect(page).toHaveURL(/tag=bitter/)
    await expect(page.getByRole('link', { name: 'Негрони', exact: true })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Мохито', exact: true })).toHaveCount(0)

    // Ссылка с фильтром открывает ту же выдачу.
    await page.reload()
    await expect(page.getByRole('checkbox', { name: 'Горький' })).toBeChecked()
    await expect(page.getByRole('link', { name: 'Джин-тоник', exact: true })).toBeVisible()
  })

  test('поиск в шапке ведёт на карточку', async ({ page }) => {
    await page.goto('/ru')
    // В шапке — поиск по сайту (на главной есть ещё большой поиск в первом экране).
    const search = page
      .getByRole('search', { name: 'Поиск по сайту' })
      .getByRole('combobox', { name: 'Поиск коктейлей' })
    await search.fill('негр')
    await page
      .getByRole('option', { name: /Негрони/ })
      .first()
      .click()
    await expect(page).toHaveURL(/\/ru\/cocktails\/negroni$/)
    await expect(page.getByRole('heading', { level: 1, name: 'Негрони' })).toBeVisible()
  })
})
