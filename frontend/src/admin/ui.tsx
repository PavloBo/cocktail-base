import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import {
  ADMIN_LOCALES,
  adminErrorCode,
  adminErrorValues,
  KNOWN_ERRORS,
  type AdminLocale,
  type TranslationState,
} from './api'

/** Ошибка запроса админки словами (с перечнем значений, если сервер их назвал). */
export function AdminError({ error }: { error: unknown }) {
  const { t } = useTranslation()
  const code = adminErrorCode(error)
  if (!code) return null
  const known = (KNOWN_ERRORS as readonly string[]).includes(code)
  const key = known ? (code as (typeof KNOWN_ERRORS)[number]) : 'unknown'
  const values = adminErrorValues(error)
  return (
    <p role="alert" className="text-sm text-warning">
      {t(`admin.errors.${key}`)}
      {values.length > 0 && `: ${values.join(', ')}`}
    </p>
  )
}

const STATE_CLASS: Record<TranslationState, string> = {
  reviewed: 'border-border text-muted',
  draft: 'border-warning text-warning',
  missing: 'border-dashed border-border text-muted line-through',
}

/** Состояние переводов: ru ✓, uk — черновик, en — нет. */
export function TranslationBadges({ states }: { states: Record<AdminLocale, TranslationState> }) {
  const { t } = useTranslation()
  return (
    <ul className="flex gap-1">
      {ADMIN_LOCALES.map((locale) => (
        <li
          key={locale}
          className={`rounded border px-1.5 text-xs uppercase ${STATE_CLASS[states[locale]]}`}
          title={t(`admin.translationState.${states[locale]}`)}
        >
          {locale}
          <span className="sr-only">: {t(`admin.translationState.${states[locale]}`)}</span>
        </li>
      ))}
    </ul>
  )
}

/** Удаление в два шага: «Удалить» → «Да, удалить» / «Отмена». */
export function ConfirmDelete({
  onConfirm,
  pending,
  label,
  warning,
}: {
  onConfirm: () => void
  pending?: boolean
  label?: string
  /** Что ещё пропадёт вместе с записью — показывается перед «Да, удалить». */
  warning?: string
}) {
  const { t } = useTranslation()
  const [asking, setAsking] = useState(false)
  if (!asking)
    return (
      <button
        type="button"
        className="btn btn-secondary px-3 py-1 text-sm"
        onClick={() => setAsking(true)}
      >
        {label ?? t('admin.delete')}
      </button>
    )
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      {warning && <span className="text-sm text-warning">{warning}</span>}
      <button
        type="button"
        className="btn btn-primary px-3 py-1 text-sm"
        disabled={pending}
        onClick={() => {
          onConfirm()
          setAsking(false)
        }}
      >
        {t('admin.confirmDelete')}
      </button>
      <button
        type="button"
        className="btn btn-secondary px-3 py-1 text-sm"
        onClick={() => setAsking(false)}
      >
        {t('admin.cancel')}
      </button>
    </span>
  )
}

export function Labeled({
  label,
  id,
  children,
}: {
  label: string
  id: string
  children: ReactNode
}) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children}
    </div>
  )
}

export function PageTitle({ children }: { children: ReactNode }) {
  return <h1 className="text-2xl font-semibold tracking-tight">{children}</h1>
}

/** Поля, которые не прошли проверку до отправки. */
export function InvalidFields({ fields }: { fields: string[] }) {
  const { t } = useTranslation()
  if (fields.length === 0) return null
  return (
    <p role="alert" className="text-sm text-warning">
      {t('admin.errors.invalid_input')}: {fields.join(', ')}
    </p>
  )
}
