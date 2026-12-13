import { useEffect, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { ApiError } from '../api/client'
import { useAgeGate } from '../age-gate/context'
import { useSession } from '../auth/session'
import { Loading, LoadError } from '../components/QueryState'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { type ShoppingItem, usePersonalActions, useShoppingList } from './api'
import { NeedLogin } from './NeedLogin'

interface Group {
  key: string
  name: string
  items: ShoppingItem[]
}

/** Позиции приходят упорядоченными по категориям — собираем подряд идущие. */
function groupByCategory(items: ShoppingItem[], other: string): Group[] {
  const groups: Group[] = []
  for (const item of items) {
    const key = item.category?.slug ?? ''
    const last = groups.at(-1)
    if (last && last.key === key) last.items.push(item)
    else groups.push({ key, name: item.category?.name ?? other, items: [item] })
  }
  return groups
}

export function ShoppingListPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('personal.shoppingTitle'))
  const session = useSession()
  const list = useShoppingList()
  const actions = usePersonalActions()
  const ageGate = useAgeGate()
  const heading = useRef<HTMLHeadingElement>(null)
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [confirmClear, setConfirmClear] = useState(false)
  // Кнопки подтверждения сменяют друг друга: фокус переводим на появившуюся.
  const [focusTarget, setFocusTarget] = useState<'yes' | 'clear' | null>(null)
  const yesButton = useRef<HTMLButtonElement>(null)
  const clearButton = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (focusTarget === 'yes') yesButton.current?.focus()
    if (focusTarget === 'clear') clearButton.current?.focus()
  }, [focusTarget, confirmClear])

  const title = (
    <h1 ref={heading} tabIndex={-1} className="text-3xl font-semibold tracking-tight">
      {t('personal.shoppingTitle')}
    </h1>
  )
  if (session.isPending) return <Loading />
  if (!session.data?.user) return <NeedLogin title={title} />

  // Строка исчезает из списка — фокус на заголовок, итог — в сообщение.
  const run = async (key: string, action: () => Promise<void>, done: string) => {
    setBusy(key)
    try {
      await action()
      setMessage({ text: done })
      heading.current?.focus()
    } catch (error) {
      const full = error instanceof ApiError && error.detail === 'bar_full'
      setMessage({ text: full ? t('personal.barFull') : t('personal.saveError'), error: true })
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <header className="flex flex-col gap-2">
        {title}
        <p className="text-muted">{t('personal.shoppingLead')}</p>
      </header>
      <p role="status" className={message?.error ? 'text-warning' : 'text-success'}>
        {message?.text ?? ''}
      </p>
      {list.isPending ? (
        <Loading />
      ) : list.isError ? (
        <LoadError onRetry={() => void list.refetch()} />
      ) : (
        <>
          {list.data.hidden_alcoholic > 0 && ageGate.status !== 'confirmed' && (
            <p className="flex flex-wrap gap-x-3 text-sm text-muted">
              <span>{t('bar.hidden', { count: list.data.hidden_alcoholic })}</span>
              <button type="button" onClick={ageGate.requestConfirmation} className="link">
                {t('home.showAlcohol')}
              </button>
            </p>
          )}
          {list.data.items.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-border px-4 py-10 text-center text-muted">
              {t('personal.shoppingEmpty')}
            </p>
          ) : (
            <>
              {groupByCategory(list.data.items, t('personal.otherCategory')).map((group) => (
                <ShoppingGroup
                  key={group.key}
                  group={group}
                  busy={busy}
                  onBought={(item) =>
                    void run(
                      item.ingredient.slug,
                      () => actions.markBought(item.ingredient.slug),
                      t('personal.boughtDone', { name: item.ingredient.name }),
                    )
                  }
                  onRemove={(item) =>
                    void run(
                      item.ingredient.slug,
                      () => actions.removeFromShopping(item.ingredient.slug),
                      t('personal.removed', { name: item.ingredient.name }),
                    )
                  }
                />
              ))}
              <div className="flex flex-wrap items-center gap-3">
                {confirmClear ? (
                  <>
                    <span>{t('personal.clearConfirm')}</span>
                    <button
                      ref={yesButton}
                      type="button"
                      disabled={busy !== null}
                      onClick={() => {
                        setConfirmClear(false)
                        setFocusTarget(null)
                        void run('*', actions.clearShopping, t('personal.cleared'))
                      }}
                      className="btn btn-primary px-3 py-1 text-sm"
                    >
                      {t('personal.clearYes')}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setConfirmClear(false)
                        setFocusTarget('clear')
                      }}
                      className="btn btn-secondary px-3 py-1 text-sm"
                    >
                      {t('bar.cancel')}
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    ref={clearButton}
                    onClick={() => {
                      setConfirmClear(true)
                      setFocusTarget('yes')
                    }}
                    className="btn btn-secondary px-3 py-1 text-sm"
                  >
                    {t('personal.clear')}
                  </button>
                )}
              </div>
            </>
          )}
        </>
      )}
    </div>
  )
}

function ShoppingGroup({
  group,
  busy,
  onBought,
  onRemove,
}: {
  group: Group
  busy: string | null
  onBought: (item: ShoppingItem) => void
  onRemove: (item: ShoppingItem) => void
}) {
  const { t } = useTranslation()
  const language = useLanguage()
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h2 id={id} className="text-lg font-semibold">
        {group.name}
      </h2>
      <ul className="divide-y divide-border rounded-2xl border border-border bg-surface">
        {group.items.map((item) => (
          <li
            key={item.ingredient.slug}
            className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3"
          >
            <div className="flex flex-col">
              <Link
                to={localePath(language, `/ingredients/${item.ingredient.slug}`)}
                className="font-medium hover:text-accent"
              >
                {item.ingredient.name}
              </Link>
              {item.cocktails.length > 0 && (
                <span className="text-sm text-muted">
                  {t('personal.forCocktails')}{' '}
                  {item.cocktails.map((cocktail, index) => (
                    <span key={cocktail.slug}>
                      {index > 0 && ', '}
                      <Link
                        to={localePath(language, `/cocktails/${cocktail.slug}`)}
                        className="link"
                      >
                        {cocktail.name}
                      </Link>
                    </span>
                  ))}
                </span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => onBought(item)}
                aria-label={t('personal.boughtLabel', { name: item.ingredient.name })}
                className="btn btn-primary px-3 py-1 text-sm disabled:opacity-50"
              >
                {t('personal.bought')}
              </button>
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => onRemove(item)}
                aria-label={t('personal.removeLabel', { name: item.ingredient.name })}
                title={t('personal.removeLabel', { name: item.ingredient.name })}
                className="flex size-8 items-center justify-center rounded-full text-muted hover:bg-border/60 hover:text-text disabled:opacity-50"
              >
                <svg viewBox="0 0 20 20" className="size-3.5" aria-hidden="true">
                  <path
                    d="M5 5l10 10M15 5L5 15"
                    stroke="currentColor"
                    strokeWidth="2"
                    fill="none"
                  />
                </svg>
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
