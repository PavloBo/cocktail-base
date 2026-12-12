import { useEffect, useId, useRef } from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'

interface Props {
  onConfirm: () => void
  onDecline: () => void
  onDismiss: () => void
}

const FOCUSABLE =
  'button:not([disabled]), a[href], input:not([disabled]), [tabindex]:not([tabindex="-1"])'

/** Модальный диалог: фокус внутри, Esc закрывает, после закрытия фокус возвращается. */
export function AgeGateModal({ onConfirm, onDecline, onDismiss }: Props) {
  const { t } = useTranslation()
  const dialogRef = useRef<HTMLDivElement>(null)
  const confirmRef = useRef<HTMLButtonElement>(null)
  const titleId = useId()
  const textId = useId()

  useEffect(() => {
    const previouslyFocused = document.activeElement as HTMLElement | null
    const { overflow } = document.body.style
    document.body.style.overflow = 'hidden'
    confirmRef.current?.focus()
    return () => {
      document.body.style.overflow = overflow
      previouslyFocused?.focus?.()
    }
  }, [])

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'Escape') {
      event.stopPropagation()
      onDismiss()
      return
    }
    if (event.key !== 'Tab' || !dialogRef.current) return
    const items = [...dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE)]
    if (items.length === 0) return
    const first = items[0]
    const last = items[items.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first.focus()
    }
  }

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={textId}
        onKeyDown={onKeyDown}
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
    document.body,
  )
}
