import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import { useAuthActions } from '../auth/session'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { AuthCard, FormError, Notice } from './Form'

/** Переход по ссылке из письма: подтверждаем email и входим. */
export function VerifyEmailPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('account.verifyTitle'))
  const language = useLanguage()
  const [params, setParams] = useSearchParams()
  // Токен — в состоянии, а из адресной строки (и истории браузера) убираем.
  const [token] = useState(() => params.get('token'))
  useEffect(() => {
    if (params.has('token')) setParams({}, { replace: true })
  }, [params, setParams])
  const actions = useAuthActions()
  const [state, setState] = useState<'pending' | 'done' | { error: unknown }>(
    token ? 'pending' : { error: { detail: 'invalid_token' } },
  )
  // StrictMode вызывает эффект дважды — подтверждаем один раз.
  const started = useRef(false)

  useEffect(() => {
    if (!token || started.current) return
    started.current = true
    actions.verifyEmail(token).then(
      () => setState('done'),
      (error: unknown) => setState({ error }),
    )
  }, [token, actions])

  return (
    <AuthCard title={t('account.verifyTitle')}>
      {state === 'pending' && (
        <p role="status" className="text-muted">
          {t('account.verifying')}
        </p>
      )}
      {state === 'done' && <Notice>{t('account.verified')}</Notice>}
      {typeof state === 'object' && <FormError error={state.error} />}
      <div className="flex flex-wrap gap-3">
        {state === 'done' ? (
          <Link to={localePath(language, '/bar')} className="btn btn-primary">
            {t('nav.bar')}
          </Link>
        ) : (
          typeof state === 'object' && (
            <Link to={localePath(language, '/login')} className="btn btn-primary">
              {t('account.toLogin')}
            </Link>
          )
        )}
        <Link to={localePath(language)} className="btn btn-secondary">
          {t('account.toHome')}
        </Link>
      </div>
    </AuthCard>
  )
}
