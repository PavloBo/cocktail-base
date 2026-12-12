import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { STORAGE_KEYS } from '../lib/storage'
import { needsAgeGate } from './ageGate'
import { AgeGated } from './AgeGated'
import { AgeGateProvider } from './AgeGateProvider'

function renderGated(isAlcoholic: boolean) {
  return render(
    <AgeGateProvider>
      <AgeGated isAlcoholic={isAlcoholic}>
        <p>Рецепт</p>
      </AgeGated>
    </AgeGateProvider>,
  )
}

describe('needsAgeGate', () => {
  it('закрывает только алкогольное без подтверждения', () => {
    expect(needsAgeGate(false, 'unknown')).toBe(false)
    expect(needsAgeGate(false, 'declined')).toBe(false)
    expect(needsAgeGate(true, 'unknown')).toBe(true)
    expect(needsAgeGate(true, 'declined')).toBe(true)
    expect(needsAgeGate(true, 'confirmed')).toBe(false)
  })
})

describe('гейт 18+', () => {
  it('безалкогольный контент показывается без модалки', () => {
    renderGated(false)
    expect(screen.getByText('Рецепт')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('алкогольный контент открывает модалку и скрыт до ответа', () => {
    renderGated(true)
    expect(screen.getByRole('dialog', { name: 'Вам есть 18 лет?' })).toBeInTheDocument()
    expect(screen.queryByText('Рецепт')).not.toBeInTheDocument()
  })

  it('после «Да» контент виден, и модалка больше не появляется', async () => {
    const user = userEvent.setup()
    const { unmount } = renderGated(true)
    await user.click(screen.getByRole('button', { name: 'Да, мне есть 18' }))
    expect(screen.getByText('Рецепт')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(localStorage.getItem(STORAGE_KEYS.ageGate)).toBe('confirmed')

    unmount()
    renderGated(true) // как после перезагрузки страницы
    expect(screen.getByText('Рецепт')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('после «Нет» контент скрыт, модалка сама не открывается, но можно передумать', async () => {
    const user = userEvent.setup()
    const { unmount } = renderGated(true)
    await user.click(screen.getByRole('button', { name: 'Нет' }))
    expect(screen.queryByText('Рецепт')).not.toBeInTheDocument()
    expect(screen.getByText('Алкогольный контент скрыт')).toBeInTheDocument()

    unmount()
    renderGated(true)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.queryByText('Рецепт')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Подтвердить возраст' }))
    await user.click(screen.getByRole('button', { name: 'Да, мне есть 18' }))
    expect(screen.getByText('Рецепт')).toBeInTheDocument()
  })

  it('Esc закрывает модалку без ответа и не открывает её снова', async () => {
    const user = userEvent.setup()
    renderGated(true)
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.queryByText('Рецепт')).not.toBeInTheDocument()
    expect(localStorage.getItem(STORAGE_KEYS.ageGate)).toBeNull()
  })

  it('фокус остаётся внутри модалки', async () => {
    const user = userEvent.setup()
    renderGated(true)
    const confirm = screen.getByRole('button', { name: 'Да, мне есть 18' })
    expect(confirm).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Нет' })).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('button', { name: 'Закрыть' })).toHaveFocus()
    await user.tab()
    expect(confirm).toHaveFocus()
  })

  it('Esc работает, даже если фокус ушёл на страницу, и Tab возвращает его в диалог', async () => {
    const user = userEvent.setup()
    renderGated(true)
    ;(document.activeElement as HTMLElement).blur()
    expect(document.body).toHaveFocus()
    await user.tab()
    expect(screen.getByRole('dialog')).toContainElement(document.activeElement as HTMLElement)
    ;(document.activeElement as HTMLElement).blur()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('уход со страницы с алкогольным контентом закрывает модалку', () => {
    const { unmount } = renderGated(true)
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    unmount()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(document.body.style.overflow).toBe('')
  })

  it('ответ из другой вкладки применяется', () => {
    renderGated(true)
    act(() => {
      localStorage.setItem(STORAGE_KEYS.ageGate, 'confirmed')
      window.dispatchEvent(new StorageEvent('storage', { key: STORAGE_KEYS.ageGate }))
    })
    expect(screen.getByText('Рецепт')).toBeInTheDocument()
  })
})
