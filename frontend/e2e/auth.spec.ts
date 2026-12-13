import { expect, mailLink, PASSWORD, test, uniqueEmail } from './fixtures'

test('регистрация по ссылке из письма, выход и вход', async ({ page }) => {
  const email = uniqueEmail('signup')
  await page.goto('/ru/register')
  await page.getByLabel('Email').fill(email)
  await page.getByRole('textbox', { name: 'Пароль' }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Зарегистрироваться' }).click()
  await expect(page.getByRole('heading', { name: 'Проверьте почту' })).toBeVisible()

  await page.goto(await mailLink(email, '/ru/verify-email'))
  // Ссылка подтверждает email и сразу входит.
  await expect(page.getByRole('link', { name: 'Избранное' })).toBeVisible()

  await page.goto('/ru/profile')
  await page.getByRole('button', { name: 'Выйти' }).click()
  await expect(page.getByRole('link', { name: 'Войти' }).first()).toBeVisible()

  await page.goto('/ru/login')
  await page.getByLabel('Email').fill(email)
  await page.getByRole('textbox', { name: 'Пароль' }).fill('wrong-password-1')
  await page.getByRole('button', { name: 'Войти' }).last().click()
  await expect(page.getByRole('alert')).toBeVisible()
  await page.getByRole('textbox', { name: 'Пароль' }).fill(PASSWORD)
  await page.getByRole('button', { name: 'Войти' }).last().click()
  await expect(page.getByRole('link', { name: 'Избранное' })).toBeVisible()
})
