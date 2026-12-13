import { useId, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router'
import { useSession } from '../auth/session'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useCocktailPersonal, usePersonalActions } from './api'

/** «Войдите, чтобы…» со ссылкой, возвращающей на эту же страницу. */
export function SignInPrompt({ text }: { text: string }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const { pathname, search } = useLocation()
  return (
    <p className="text-sm text-muted">
      {text}{' '}
      <Link
        to={localePath(language, `/login?next=${encodeURIComponent(pathname + search)}`)}
        className="link"
      >
        {t('nav.login')}
      </Link>
    </p>
  )
}

function HeartIcon({ filled }: { filled: boolean }) {
  return (
    <svg viewBox="0 0 20 20" className="size-4" aria-hidden="true">
      <path
        d="M10 17s-6.5-4-6.5-8.5A3.5 3.5 0 0 1 10 6a3.5 3.5 0 0 1 6.5 2.5C16.5 13 10 17 10 17z"
        stroke="currentColor"
        strokeWidth="1.6"
        fill={filled ? 'currentColor' : 'none'}
      />
    </svg>
  )
}

/** Кнопка «В избранное» под названием коктейля (только для вошедших). */
export function FavoriteButton({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const personal = useCocktailPersonal(slug)
  const actions = usePersonalActions()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  if (!personal.data) return null
  const favorite = personal.data.favorite

  const toggle = async () => {
    setBusy(true)
    setFailed(false)
    try {
      await actions.setFavorite(slug, !favorite)
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <span className="inline-flex items-center gap-3">
      <button
        type="button"
        aria-pressed={favorite}
        disabled={busy}
        onClick={() => void toggle()}
        className={`btn gap-2 px-3 py-1 text-sm disabled:opacity-50 ${favorite ? 'btn-primary' : 'btn-secondary'}`}
      >
        <HeartIcon filled={favorite} />
        {favorite ? t('personal.favoriteOn') : t('personal.favorite')}
      </button>
      {failed && (
        <span role="alert" className="text-sm text-warning">
          {t('personal.saveError')}
        </span>
      )}
    </span>
  )
}

/** «Недостающее — в список покупок» под ингредиентами. */
export function ShoppingButton({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const session = useSession()
  const actions = usePersonalActions()
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<{ added: number } | 'error' | null>(null)
  if (!session.data?.user) return null

  const add = async () => {
    setBusy(true)
    try {
      const response = await actions.addToShopping([slug])
      setResult({ added: response.added.length })
    } catch {
      setResult('error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
      <button
        type="button"
        disabled={busy}
        onClick={() => void add()}
        className="btn btn-secondary px-3 py-1 text-sm disabled:opacity-50"
      >
        {t('personal.addMissing')}
      </button>
      <p role="status" className="text-sm text-muted">
        {result === 'error' ? (
          <span className="text-warning">{t('personal.saveError')}</span>
        ) : result ? (
          <>
            {result.added
              ? t('personal.addedToShopping', { count: result.added })
              : t('personal.nothingMissing')}{' '}
            <Link to={localePath(language, '/shopping-list')} className="link">
              {t('personal.openShoppingList')}
            </Link>
          </>
        ) : null}
      </p>
    </div>
  )
}

/** Оценка 1–5 и заметка: видны только владельцу. */
export function RatingSection({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const ids = { title: useId(), note: useId(), hint: useId() }
  const session = useSession()
  const personal = useCocktailPersonal(slug)
  const actions = usePersonalActions()
  const saved = personal.data
  const [note, setNote] = useState<string | null>(null)
  const [status, setStatus] = useState<'saved' | 'error' | null>(null)
  const [busy, setBusy] = useState(false)

  if (session.isPending) return null
  const heading = (
    <h2 id={ids.title} className="text-xl font-semibold">
      {t('personal.ratingTitle')}
    </h2>
  )
  if (!session.data?.user) {
    return (
      <section aria-labelledby={ids.title} className="flex flex-col gap-2">
        {heading}
        <SignInPrompt text={t('personal.guestPrompt')} />
      </section>
    )
  }
  if (!saved) return null
  const noteValue = note ?? saved.note ?? ''

  const save = async (rating: number | null, text: string | null) => {
    setBusy(true)
    setStatus(null)
    try {
      const result = await actions.saveRating(slug, rating, text)
      setNote(null) // дальше показываем сохранённое (сервер обрезает пробелы)
      setStatus(result ? 'saved' : null)
    } catch {
      setStatus('error')
    } finally {
      setBusy(false)
    }
  }
  const onSubmit = (event: FormEvent) => {
    event.preventDefault()
    void save(saved.rating, noteValue)
  }

  return (
    <section aria-labelledby={ids.title} className="flex flex-col gap-3">
      {heading}
      <div className="flex flex-wrap items-center gap-3">
        <div role="radiogroup" aria-label={t('personal.rating')} className="flex gap-1">
          {[1, 2, 3, 4, 5].map((value) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={saved.rating === value}
              aria-label={t('personal.ratingValue', { value })}
              disabled={busy}
              onClick={() => void save(value, saved.note)}
              className={`text-2xl leading-none ${
                saved.rating !== null && value <= saved.rating
                  ? 'text-accent'
                  : 'text-border hover:text-muted'
              }`}
            >
              ★
            </button>
          ))}
        </div>
        {saved.rating !== null && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void save(null, saved.note)}
            className="link text-sm"
          >
            {t('personal.clearRating')}
          </button>
        )}
      </div>
      <form onSubmit={onSubmit} className="flex flex-col gap-2">
        <label htmlFor={ids.note} className="text-sm font-medium">
          {t('personal.note')}
        </label>
        <textarea
          id={ids.note}
          aria-describedby={ids.hint}
          value={noteValue}
          maxLength={2000}
          rows={3}
          placeholder={t('personal.notePlaceholder')}
          onChange={(event) => {
            setNote(event.target.value)
            setStatus(null)
          }}
          className="rounded-xl border border-input-border bg-surface px-3 py-2"
        />
        <p id={ids.hint} className="text-sm text-muted">
          {t('personal.noteHint')}
        </p>
        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={busy || noteValue === (saved.note ?? '')}
            className="btn btn-secondary self-start px-3 py-1 text-sm disabled:opacity-50"
          >
            {t('personal.saveNote')}
          </button>
          <p role="status" className="text-sm">
            {status === 'saved' && <span className="text-success">{t('personal.saved')}</span>}
            {status === 'error' && <span className="text-warning">{t('personal.saveError')}</span>}
          </p>
        </div>
      </form>
    </section>
  )
}
