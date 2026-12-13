import { useId, useState, type InputHTMLAttributes, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { errorCode } from '../auth/session'

export const INPUT_CLASS =
  'w-full rounded-xl border border-input-border bg-surface px-3 py-2 disabled:opacity-60'

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  hint?: string
}

/** Поле с подписью и подсказкой (подсказка связана через aria-describedby). */
export function Field({ label, hint, id, ...input }: FieldProps) {
  const generated = useId()
  const inputId = id ?? generated
  const hintId = `${inputId}-hint`
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={inputId} className="text-sm font-medium">
        {label}
      </label>
      <input
        id={inputId}
        aria-describedby={hint ? hintId : undefined}
        className={INPUT_CLASS}
        {...input}
      />
      {hint && (
        <p id={hintId} className="text-xs text-muted">
          {hint}
        </p>
      )}
    </div>
  )
}

/** Пароль с переключателем «показать». */
export function PasswordField(props: Omit<FieldProps, 'type'>) {
  const { t } = useTranslation()
  const [visible, setVisible] = useState(false)
  const id = useId()
  return (
    <div className="flex flex-col gap-1">
      <Field {...props} type={visible ? 'text' : 'password'} />
      <label htmlFor={id} className="flex items-center gap-2 text-xs text-muted">
        <input
          id={id}
          type="checkbox"
          checked={visible}
          onChange={(event) => setVisible(event.target.checked)}
        />
        {t('account.showPassword')}
      </label>
    </div>
  )
}

/** Ошибка формы: текст по коду ответа API. role=alert — объявляется сразу. */
export function FormError({ error, children }: { error: unknown; children?: ReactNode }) {
  const { t } = useTranslation()
  const code = errorCode(error)
  if (!code) return null
  const known = [
    'invalid_credentials',
    'email_not_verified',
    'invalid_token',
    'already_verified',
    'reauth_required',
    'wrong_password',
    'confirmation_failed',
    'too_many_requests',
    'invalid_input',
    'google',
  ]
  const key = known.includes(code) ? code : 'unknown'
  return (
    <div role="alert" className="rounded-xl border border-warning/50 px-3 py-2 text-sm">
      <p className="text-warning">{t(`account.errors.${key}` as 'account.errors.unknown')}</p>
      {children}
    </div>
  )
}

/** Карточка формы входа/регистрации по центру страницы. */
export function AuthCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mx-auto flex max-w-md flex-col gap-6">
      <h1 className="text-3xl font-semibold tracking-tight">{title}</h1>
      <div className="flex flex-col gap-5 rounded-2xl border border-border bg-surface p-6">
        {children}
      </div>
    </div>
  )
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <p role="status" className="rounded-xl border border-success/50 px-3 py-2 text-sm">
      {children}
    </p>
  )
}
