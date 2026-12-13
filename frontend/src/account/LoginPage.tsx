import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router'
import { errorCode, googleLoginUrl, safeNext, useAuthActions, useSession } from '../auth/session'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { AuthCard, Field, FormError, Notice, PasswordField } from './Form'

/** Вход по email и паролю или через Google. ?next= — куда вернуться. */
export function LoginPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('account.loginTitle'))
  const language = useLanguage()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'), localePath(language))
  const session = useSession()
  const actions = useAuthActions()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(
    // Ошибка возврата из Google приходит в адресе (бэкенд редиректит сюда).
    ['google', 'too_many_requests'].includes(params.get('error') ?? '')
      ? { detail: params.get('error') }
      : null,
  )
  const [resent, setResent] = useState(false)
  const [resendError, setResendError] = useState<unknown>(null)

  if (session.data?.user && !pending) return <Navigate to={next} replace />

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setPending(true)
    setError(null)
    setResent(false)
    try {
      await actions.login(email, password)
      void navigate(next, { replace: true })
    } catch (caught) {
      setError(caught)
      setPending(false)
    }
  }

  return (
    <AuthCard title={t('account.loginTitle')}>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field
          label={t('account.email')}
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <PasswordField
          label={t('account.password')}
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <FormError error={error}>
          {errorCode(error) === 'email_not_verified' && !resent && (
            <button
              type="button"
              className="link mt-1 text-sm"
              onClick={() => {
                void actions.resendVerification(email).then(
                  () => setResent(true),
                  (caught: unknown) => setResendError(caught),
                )
              }}
            >
              {t('account.resend')}
            </button>
          )}
        </FormError>
        {resent && <Notice>{t('account.resent')}</Notice>}
        <FormError error={resendError} />
        <button type="submit" className="btn btn-primary" disabled={pending}>
          {t('account.loginSubmit')}
        </button>
        <Link to={localePath(language, '/reset-password')} className="link self-start text-sm">
          {t('account.forgot')}
        </Link>
      </form>
      {session.data?.google && (
        <>
          <p className="text-center text-sm text-muted">{t('account.or')}</p>
          <a href={googleLoginUrl(language, next)} className="btn btn-secondary">
            {t('account.google')}
          </a>
        </>
      )}
      <p className="text-sm text-muted">
        {t('account.noAccount')}{' '}
        <Link
          to={localePath(language, `/register?next=${encodeURIComponent(next)}`)}
          className="link"
        >
          {t('account.toRegister')}
        </Link>
      </p>
    </AuthCard>
  )
}
