import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate } from 'react-router'
import {
  errorCode,
  googleLoginUrl,
  useAuthActions,
  useSession,
  type Profile,
} from '../auth/session'
import { Loading } from '../components/QueryState'
import { LANGUAGES, type Language } from '../i18n/languages'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { STORAGE_KEYS, writeStorage } from '../lib/storage'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { useTheme } from '../theme/context'
import { THEME_PREFERENCES, type ThemePreference } from '../theme/theme'
import { Field, FormError, INPUT_CLASS, Notice, PasswordField } from './Form'

const LANGUAGE_NAMES: Record<Language, string> = { ru: 'Русский', uk: 'Українська', en: 'English' }

export function ProfilePage() {
  const { t } = useTranslation()
  useDocumentTitle(t('account.profileTitle'))
  const language = useLanguage()
  const { pathname, search } = useLocation()
  const session = useSession()
  const user = session.data?.user

  if (session.isPending) return <Loading />
  if (!user) {
    return (
      <div className="mx-auto flex max-w-md flex-col gap-4">
        <h1 className="text-3xl font-semibold tracking-tight">{t('account.profileTitle')}</h1>
        <p className="text-muted">{t('account.needLogin')}</p>
        <Link
          to={localePath(language, `/login?next=${encodeURIComponent(pathname + search)}`)}
          className="btn btn-primary self-start"
        >
          {t('nav.login')}
        </Link>
      </div>
    )
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-8">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">{t('account.profileTitle')}</h1>
        <p className="mt-2 text-muted">{t('account.signedInAs', { email: user.email })}</p>
      </header>
      <Settings user={user} />
      <PasswordSection user={user} google={session.data?.google ?? false} />
      <LogoutSection />
      <DeleteSection user={user} />
    </div>
  )
}

function Section({
  id,
  title,
  children,
}: {
  id: string
  title: string
  children: React.ReactNode
}) {
  return (
    <section
      aria-labelledby={id}
      className="flex flex-col gap-4 rounded-2xl border border-border bg-surface p-6"
    >
      <h2 id={id} className="text-xl font-semibold">
        {title}
      </h2>
      {children}
    </section>
  )
}

function Select<T extends string>({
  id,
  label,
  value,
  options,
  onChange,
}: {
  id: string
  label: string
  value: T
  options: readonly { value: T; label: string }[]
  onChange: (value: T) => void
}) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value as T)}
        className={INPUT_CLASS}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  )
}

function Settings({ user }: { user: Profile }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const actions = useAuthActions()
  const theme = useTheme()
  const [name, setName] = useState(user.display_name ?? '')
  const [locale, setLocale] = useState<Language>(user.locale)
  const [themeValue, setThemeValue] = useState<ThemePreference>(user.theme)
  const [units, setUnits] = useState(user.units)
  const [status, setStatus] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [error, setError] = useState<unknown>(null)
  // Профиль могли изменить не из формы (сверка темы при входе, единицы на странице
  // рецепта) — подхватываем, пока пользователь не начал править форму сам.
  const [dirty, setDirty] = useState(false)
  const [shown, setShown] = useState(user)
  if (shown !== user) {
    setShown(user)
    if (!dirty) {
      setName(user.display_name ?? '')
      setLocale(user.locale)
      setThemeValue(user.theme)
      setUnits(user.units)
    }
  }
  const edit =
    <T,>(set: (value: T) => void) =>
    (value: T) => {
      setDirty(true)
      set(value)
    }

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setStatus('saving')
    setError(null)
    try {
      await actions.updateProfile({
        display_name: name.trim() || null,
        locale,
        theme: themeValue,
        units,
      })
      theme.setPreference(themeValue)
      writeStorage(STORAGE_KEYS.units, units === 'ml' ? null : units)
      setDirty(false)
      setStatus('saved')
      if (locale !== language) void navigate(localePath(locale, '/profile'))
    } catch (caught) {
      setError(caught)
      setStatus('idle')
    }
  }

  return (
    <Section id="profile-settings" title={t('account.settings')}>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <Field
          label={t('account.displayName')}
          maxLength={100}
          value={name}
          onChange={(event) => edit(setName)(event.target.value)}
        />
        <div className="grid gap-4 sm:grid-cols-3">
          <Select
            id="profile-locale"
            label={t('account.language')}
            value={locale}
            options={LANGUAGES.map((value) => ({ value, label: LANGUAGE_NAMES[value] }))}
            onChange={edit(setLocale)}
          />
          <Select
            id="profile-theme"
            label={t('account.theme')}
            value={themeValue}
            options={THEME_PREFERENCES.map((value) => ({ value, label: t(`theme.${value}`) }))}
            onChange={edit(setThemeValue)}
          />
          <Select
            id="profile-units"
            label={t('account.units')}
            value={units}
            options={[
              { value: 'ml', label: t('account.unitsMl') },
              { value: 'oz', label: t('account.unitsOz') },
            ]}
            onChange={edit(setUnits)}
          />
        </div>
        <FormError error={error} />
        {status === 'saved' && <Notice>{t('account.saved')}</Notice>}
        <button type="submit" className="btn btn-primary self-start" disabled={status === 'saving'}>
          {t('account.save')}
        </button>
      </form>
    </Section>
  )
}

function PasswordSection({ user, google }: { user: Profile; google: boolean }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const actions = useAuthActions()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [done, setDone] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setPending(true)
    setError(null)
    setDone(false)
    try {
      await actions.changePassword(user.has_password ? current : null, next)
      setCurrent('')
      setNext('')
      setDone(true)
    } catch (caught) {
      setError(caught)
    } finally {
      setPending(false)
    }
  }

  return (
    <Section id="profile-password" title={t('account.passwordTitle')}>
      {!user.has_password && <p className="text-sm text-muted">{t('account.setPasswordLead')}</p>}
      <form onSubmit={submit} className="flex flex-col gap-4">
        {/* Подсказка менеджеру паролей, чей это пароль. */}
        <input type="email" value={user.email} autoComplete="username" readOnly hidden />
        {user.has_password && (
          <PasswordField
            label={t('account.currentPassword')}
            autoComplete="current-password"
            required
            value={current}
            onChange={(event) => setCurrent(event.target.value)}
          />
        )}
        <PasswordField
          label={t('account.newPassword')}
          hint={t('account.passwordHint')}
          autoComplete="new-password"
          required
          minLength={8}
          maxLength={128}
          value={next}
          onChange={(event) => setNext(event.target.value)}
        />
        <FormError error={error}>
          {/* Первый пароль — только вскоре после входа: просим войти через Google снова. */}
          {errorCode(error) === 'reauth_required' && google && (
            <a href={googleLoginUrl(language, localePath(language, '/profile'))} className="link">
              {t('account.google')}
            </a>
          )}
        </FormError>
        {done && <Notice>{t('account.passwordChanged')}</Notice>}
        <button type="submit" className="btn btn-primary self-start" disabled={pending}>
          {user.has_password ? t('account.changePassword') : t('account.setPassword')}
        </button>
      </form>
    </Section>
  )
}

function LogoutSection() {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const actions = useAuthActions()
  return (
    <div>
      <button
        type="button"
        className="btn btn-secondary"
        onClick={() => {
          void actions.logout().then(() => navigate(localePath(language), { replace: true }))
        }}
      >
        {t('account.logout')}
      </button>
    </div>
  )
}

function DeleteSection({ user }: { user: Profile }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const navigate = useNavigate()
  const actions = useAuthActions()
  const [confirmation, setConfirmation] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setPending(true)
    setError(null)
    try {
      await actions.deleteAccount(
        user.has_password ? { password: confirmation } : { email: confirmation },
      )
      void navigate(localePath(language), { replace: true })
    } catch (caught) {
      setError(caught)
      setPending(false)
    }
  }

  return (
    <Section id="profile-delete" title={t('account.deleteTitle')}>
      <p className="text-sm text-muted">{t('account.deleteLead')}</p>
      <form onSubmit={submit} className="flex flex-col gap-4">
        {user.has_password ? (
          <PasswordField
            label={t('account.deleteConfirmPassword')}
            autoComplete="current-password"
            required
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
          />
        ) : (
          <Field
            label={t('account.deleteConfirmEmail')}
            type="email"
            autoComplete="off"
            required
            value={confirmation}
            onChange={(event) => setConfirmation(event.target.value)}
          />
        )}
        <FormError error={error}>
          {/* Без пароля удалить можно только вскоре после входа. */}
          {errorCode(error) === 'reauth_required' && (
            <a href={googleLoginUrl(language, localePath(language, '/profile'))} className="link">
              {t('account.google')}
            </a>
          )}
        </FormError>
        <button
          type="submit"
          className="btn self-start border border-warning text-warning"
          disabled={pending}
        >
          {t('account.deleteSubmit')}
        </button>
      </form>
    </Section>
  )
}
