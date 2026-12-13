import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate, useSearchParams } from 'react-router'
import { googleLoginUrl, safeNext, useAuthActions, useSession } from '../auth/session'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { AuthCard, Field, FormError, Notice, PasswordField } from './Form'

const PASSWORD_MIN = 8

/** Регистрация: после отправки — «проверьте почту» (вход — по ссылке из письма). */
export function RegisterPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('account.registerTitle'))
  const language = useLanguage()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'), localePath(language))
  const session = useSession()
  const actions = useAuthActions()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [sentTo, setSentTo] = useState<string | null>(null)
  const [resent, setResent] = useState(false)
  const [resendError, setResendError] = useState<unknown>(null)

  if (session.data?.user) return <Navigate to={next} replace />

  if (sentTo) {
    return (
      <AuthCard title={t('account.checkEmailTitle')}>
        <p>{t('account.checkEmail', { email: sentTo })}</p>
        <p className="text-sm text-muted">{t('account.checkEmailHint')}</p>
        {resent ? (
          <Notice>{t('account.resent')}</Notice>
        ) : (
          <button
            type="button"
            className="btn btn-secondary self-start"
            onClick={() => {
              void actions.resendVerification(sentTo).then(
                () => setResent(true),
                (caught: unknown) => setResendError(caught),
              )
            }}
          >
            {t('account.resend')}
          </button>
        )}
        <FormError error={resendError} />
      </AuthCard>
    )
  }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    setPending(true)
    try {
      await actions.register(email, password, name)
      setSentTo(email.trim())
    } catch (caught) {
      setError(caught)
    } finally {
      setPending(false)
    }
  }

  return (
    <AuthCard title={t('account.registerTitle')}>
      <p className="text-sm text-muted">{t('account.registerLead')}</p>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field
          label={t('account.email')}
          type="email"
          autoComplete="email"
          required
          maxLength={254}
          value={email}
          onChange={(event) => setEmail(event.target.value)}
        />
        <PasswordField
          label={t('account.password')}
          hint={t('account.passwordHint')}
          autoComplete="new-password"
          required
          minLength={PASSWORD_MIN}
          maxLength={128}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        <Field
          label={t('account.displayName')}
          autoComplete="nickname"
          maxLength={100}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <FormError error={error} />
        <button type="submit" className="btn btn-primary" disabled={pending}>
          {t('account.registerSubmit')}
        </button>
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
        {t('account.haveAccount')}{' '}
        <Link to={localePath(language, `/login?next=${encodeURIComponent(next)}`)} className="link">
          {t('account.toLogin')}
        </Link>
      </p>
    </AuthCard>
  )
}
