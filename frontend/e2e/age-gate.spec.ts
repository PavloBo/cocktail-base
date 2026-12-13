import { expect, test } from './fixtures'

test.describe('гейт 18+', () => {
  test('безалкогольный коктейль открывается без вопроса', async ({ page }) => {
    await page.goto('/ru/cocktails/virgin-mojito')
    await expect(
      page.getByRole('heading', { level: 1, name: 'Безалкогольный мохито' }),
    ).toBeVisible()
    await expect(page.getByRole('dialog')).toHaveCount(0)
  })

  test('алкогольный — сначала вопрос; «Да» показывает рецепт и запоминается', async ({ page }) => {
    await page.goto('/ru/cocktails/negroni')
    const dialog = page.getByRole('dialog', { name: 'Вам есть 18 лет?' })
    await expect(dialog).toBeVisible()
    await expect(page.getByRole('heading', { level: 1, name: 'Негрони' })).toHaveCount(0)
    await dialog.getByRole('button', { name: 'Да, мне есть 18' }).click()
    await expect(page.getByRole('heading', { level: 1, name: 'Негрони' })).toBeVisible()
    await page.reload()
    await expect(page.getByRole('heading', { level: 1, name: 'Негрони' })).toBeVisible()
    await expect(page.getByRole('dialog')).toHaveCount(0)
  })

  test('«Нет» — алкогольное скрыто и в каталоге', async ({ page }) => {
    await page.goto('/ru/cocktails/negroni')
    await page.getByRole('button', { name: 'Нет' }).click()
    await expect(page.getByRole('heading', { name: 'Алкогольный контент скрыт' })).toBeVisible()
    await page.goto('/ru/cocktails')
    await expect(page.getByRole('link', { name: 'Безалкогольный мохито' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Негрони', exact: true })).toHaveCount(0)
  })
})
