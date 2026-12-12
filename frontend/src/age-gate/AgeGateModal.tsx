import { useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'

interface Props {
  onConfirm: () => void
  onDecline: () => void
  onDismiss: () => void
}

const FOCUSABLE =
  'button:not([disabled]), a[href], input:not([disabled]), [tabindex]:not([tabindex="-1"])'

/**
 * Модальный диалог. Всё остальное на странице получает `inert` — туда нельзя
 * попасть ни мышью, ни клавиатурой. Esc закрывает; после закрытия фокус
 * возвращается на открывшую кнопку, а если её уже нет — на основное содержимое.
 */
export function AgeGateModal({ onConfirm, onDecline, onDismiss }: Props) {
  const { t } = useTranslation()
  const [host] = useState(() => document.createElement('div'))
  const dialogRef = useRef<HTMLDivElement>(null)
  const confirmRef = useRef<HTMLButtonElement>(null)
  const dismissRef = useRef(onDismiss)
  const titleId = useId()
  const textId = useId()

  useEffect(() => {
    dismissRef.current = onDismiss
  }, [onDismiss])

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null
    document.body.append(host)
    const siblings = [...document.body.children].filter(
      (element): element is HTMLElement => element !== host && element instanceof HTMLElement,
    )
    // Атрибут, а не свойство: так его видят и тесты (jsdom), и браузер.
    const wasInert = siblings.map((element) => element.hasAttribute('inert'))
    for (const element of siblings) element.setAttribute('inert', '')
    const { overflow } = document.body.style
    document.body.style.overflow = 'hidden'
    confirmRef.current?.focus()

    // Слушаем на document: фокус может оказаться на <body> (например, после клика по фону).
    const onKeyDown = (event: KeyboardEvent) => {
      const dialog = dialogRef.current
      if (!dialog) return
      if (event.key === 'Escape') {
        event.preventDefault()
        dismissRef.current()
        return
      }
      if (event.key !== 'Tab') return
      const items = [...dialog.querySelectorAll<HTMLElement>(FOCUSABLE)]
      if (items.length === 0) return
      const first = items[0]
      const last = items[items.length - 1]
      const active = document.activeElement
      if (!dialog.contains(active)) {
        event.preventDefault()
        ;(event.shiftKey ? last : first).focus()
      } else if (event.shiftKey && active === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && active === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', onKeyDown)

    return () => {
      document.removeEventListener('keydown', onKeyDown)
      siblings.forEach((element, index) => {
        if (!wasInert[index]) element.removeAttribute('inert')
      })
      document.body.style.overflow = overflow
      host.remove()
      const target = previouslyFocused?.isConnected
        ? previouslyFocused
        : document.getElementById('main')
      target?.focus?.()
    }
  }, [host])

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      // Клик по фону не уводит фокус из диалога.
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) event.preventDefault()
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={textId}
        className="relative w-full max-w-sm rounded-2xl border border-border bg-surface p-6 shadow-xl"
      >
        <button
          type="button"
          onClick={onDismiss}
          aria-label={t('ageGate.close')}
          className="absolute top-3 right-3 rounded-full p-1 text-muted hover:text-text"
        >
          <svg viewBox="0 0 20 20" className="size-5" aria-hidden="true">
            <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="1.8" fill="none" />
          </svg>
        </button>
        <h2 id={titleId} className="pr-8 text-xl font-semibold">
          {t('ageGate.title')}
        </h2>
        <p id={textId} className="mt-2 text-muted">
          {t('ageGate.text')}
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <button ref={confirmRef} type="button" onClick={onConfirm} className="btn btn-primary">
            {t('ageGate.confirm')}
          </button>
          <button type="button" onClick={onDecline} className="btn btn-secondary">
            {t('ageGate.decline')}
          </button>
        </div>
      </div>
    </div>,
    host,
  )
}
