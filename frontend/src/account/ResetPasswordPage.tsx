import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useSearchParams } from 'react-router'
import { useAuthActions } from '../auth/session'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { AuthCard, Field, FormError, Notice, PasswordField } from './Form'

/** Без ?token — запрос письма; с токеном из письма — новый пароль. */
export function ResetPasswordPage() {
  const [params, setParams] = useSearchParams()
  // Токен — в состоянии, а из адресной строки (и истории браузера) убираем.
  const [token] = useState(() => params.get('token'))
  useEffect(() => {
    if (params.has('token')) setParams({}, { replace: true })
  }, [params, setParams])
  return token ? <NewPassword token={token} /> : <RequestLink />
}

function RequestLink() {
  const { t } = useTranslation()
  useDocumentTitle(t('account.forgotTitle'))
  const actions = useAuthActions()
  const [email, setEmail] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [sent, setSent] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setPending(true)
    setError(null)
    try {
      await actions.forgotPassword(email)
      setSent(true)
    } catch (caught) {
      setError(caught)
    } finally {
      setPending(false)
    }
  }

  return (
    <AuthCard title={t('account.forgotTitle')}>
      {sent ? (
        <Notice>{t('account.forgotSent')}</Notice>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-4">
          <p className="text-sm text-muted">{t('account.forgotLead')}</p>
          <Field
            label={t('account.email')}
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <FormError error={error} />
          <button type="submit" className="btn btn-primary" disabled={pending}>
            {t('account.forgotSubmit')}
          </button>
        </form>
      )}
    </AuthCard>
  )
}

function NewPassword({ token }: { token: string }) {
  const { t } = useTranslation()
  useDocumentTitle(t('account.resetTitle'))
  const language = useLanguage()
  const navigate = useNavigate()
  const actions = useAuthActions()
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setPending(true)
    setError(null)
    try {
      await actions.resetPassword(token, password)
      void navigate(localePath(language, '/profile'), { replace: true })
    } catch (caught) {
      setError(caught)
      setPending(false)
    }
  }

  return (
    <AuthCard title={t('account.resetTitle')}>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <PasswordField
          label={t('account.newPassword')}
          hint={t('account.passwordHint')}
          autoComplete="new-password"
          required
          minLength={8}
          maxLength={128}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <FormError error={error} />
        <button type="submit" className="btn btn-primary" disabled={pending}>
          {t('account.resetSubmit')}
        </button>
      </form>
    </AuthCard>
  )
}
