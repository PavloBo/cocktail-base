import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { track } from '../analytics/track'
import { useMatch } from '../api/catalog'
import type { IngredientRef, MatchResult } from '../api/types'
import { CocktailCard } from '../components/CocktailCard'
import { Pagination } from '../components/Pagination'
import { CardsSkeleton, LoadError } from '../components/QueryState'
import { useSession } from '../auth/session'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { isOutOfRange } from '../lib/pagination'
import { shoppingError, usePersonalActions } from '../personal/api'
import { MATCH_GROUPS as GROUPS } from './barStore'
import { useBar } from './useBar'

const PAGE_SIZE = 12

interface Props {
  group: number
  page: number
  /** replace — не плодить запись в истории (исправление номера страницы). */
  onChange: (next: { group?: number; page?: number }, options?: { replace?: boolean }) => void
}

/** Последний посчитанный состав бара — на уровне модуля: возврат на страницу бара не новый подбор. */
let lastMatch: string | null = null

/** Результаты подбора: группы «можно приготовить» / «не хватает 1» / «не хватает 2». */
export function MatchResults({ group, page, onChange }: Props) {
  const { t } = useTranslation()
  const bar = useBar()
  const match = useMatch(bar.slugs, { missing: group, page, pageSize: PAGE_SIZE })
  const counts = match.data?.counts ?? [0, 0, 0]
  // Статистика подбора: один раз на новый состав бара, когда ответ пришёл.
  const barKey = [...bar.slugs].sort().join(',')
  const found =
    match.data && !match.isPlaceholderData
      ? match.data.counts.reduce((sum, count) => sum + count, 0)
      : null
  useEffect(() => {
    if (found === null || !barKey || lastMatch === barKey) return
    lastMatch = barKey
    track({ type: 'match', ingredients: barKey.split(',').length, found })
  }, [found, barKey])
  const heading = useRef<HTMLHeadingElement>(null)
  // Что добавили кнопкой «+»: карточка с ней уходит в другую группу, поэтому
  // объявляем это и переводим фокус на заголовок результатов.
  const [added, setAdded] = useState<string | null>(null)

  // Бар изменился, и в группе стало меньше страниц — на последнюю существующую.
  const outOfRange = match.data && !match.isPlaceholderData && isOutOfRange(match.data, page)
  const lastPage = match.data ? Math.max(1, Math.ceil(match.data.total / PAGE_SIZE)) : 1
  useEffect(() => {
    if (outOfRange) onChange({ page: lastPage }, { replace: true })
  }, [outOfRange, lastPage, onChange])

  const addMissing = (ingredient: IngredientRef) => {
    bar.add(ingredient.slug)
    setAdded(ingredient.name)
    heading.current?.focus()
  }

  return (
    <section aria-labelledby="bar-results" className="flex flex-col gap-4">
      <h2 id="bar-results" ref={heading} tabIndex={-1} className="text-xl font-semibold">
        {t('bar.results')}
      </h2>
      <p role="status" className="sr-only">
        {added ? t('bar.added', { name: added }) : ''}
      </p>
      {bar.slugs.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-border px-4 py-10 text-center text-muted">
          {t('bar.startHint')}
        </p>
      ) : (
        <>
          <div role="group" aria-label={t('bar.results')} className="flex flex-wrap gap-2">
            {GROUPS.map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={group === value}
                aria-label={
                  match.data
                    ? t('bar.groupCount', { group: t(`bar.group${value}`), count: counts[value] })
                    : undefined
                }
                onClick={() => onChange({ group: value, page: 1 })}
                className={`rounded-full border px-3 py-1 text-sm ${
                  group === value
                    ? 'border-accent bg-accent text-on-accent'
                    : 'border-border hover:border-muted'
                }`}
              >
                {t(`bar.group${value}`)}{' '}
                <span className={group === value ? '' : 'text-muted'} aria-hidden="true">
                  {match.data ? counts[value] : '…'}
                </span>
              </button>
            ))}
          </div>
          {match.isPending ? (
            <CardsSkeleton />
          ) : match.isError ? (
            <LoadError onRetry={() => void match.refetch()} />
          ) : outOfRange ? (
            <CardsSkeleton />
          ) : match.data.items.length === 0 ? (
            <p className="py-10 text-center text-muted">
              {counts.some((count) => count > 0) ? t('bar.groupEmpty') : t('bar.noResults')}
            </p>
          ) : (
            <div
              className={match.isPlaceholderData ? 'opacity-60' : ''}
              aria-busy={match.isFetching}
            >
              <ul className="grid grid-cols-1 gap-4 min-[420px]:grid-cols-2 xl:grid-cols-3">
                {match.data.items.map((result) => (
                  <li key={result.cocktail.slug}>
                    <CocktailCard cocktail={result.cocktail}>
                      <MatchDetails result={result} onAdd={addMissing} />
                    </CocktailCard>
                  </li>
                ))}
              </ul>
              <Pagination
                page={page}
                pageCount={Math.ceil(match.data.total / PAGE_SIZE)}
                onChange={(next) => onChange({ page: next })}
              />
            </div>
          )}
        </>
      )}
    </section>
  )
}

function MatchDetails({
  result,
  onAdd,
}: {
  result: MatchResult
  onAdd: (ingredient: IngredientRef) => void
}) {
  const { t } = useTranslation()
  const language = useLanguage()
  const bar = useBar()
  if (!result.missing.length && !result.substitutions.length) return null
  return (
    <div className="flex flex-col gap-1.5 text-sm">
      {result.missing.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-muted">{t('bar.missing')}</span>
          {result.missing.map((ingredient) => (
            <span
              key={ingredient.slug}
              className="inline-flex items-center gap-1 rounded-full border border-border pr-px pl-2"
            >
              <Link
                to={localePath(language, `/ingredients/${ingredient.slug}`)}
                className="hover:text-accent"
              >
                {ingredient.name}
              </Link>
              <button
                type="button"
                onClick={() => onAdd(ingredient)}
                disabled={bar.isFull}
                aria-label={t('bar.addToBar', { name: ingredient.name })}
                title={t('bar.addToBar', { name: ingredient.name })}
                className="flex size-6 items-center justify-center rounded-full text-muted hover:bg-accent hover:text-on-accent disabled:opacity-40"
              >
                <svg viewBox="0 0 20 20" className="size-3.5" aria-hidden="true">
                  <path d="M10 4v12M4 10h12" stroke="currentColor" strokeWidth="2" fill="none" />
                </svg>
              </button>
            </span>
          ))}
        </div>
      )}
      {result.substitutions.map(({ ingredient, substitute }) => (
        <p key={ingredient.slug} className="text-muted">
          ↺ {t('bar.substitution', { substitute: substitute.name, ingredient: ingredient.name })}
        </p>
      ))}
      {result.missing.length > 0 && (
        <ShoppingShortcut slug={result.cocktail.slug} name={result.cocktail.name} />
      )}
    </div>
  )
}

/** Недостающее для коктейля — в список покупок (только для вошедших). */
function ShoppingShortcut({ slug, name }: { slug: string; name: string }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const session = useSession()
  const actions = usePersonalActions()
  const [state, setState] = useState<'idle' | 'busy' | 'done' | 'full' | 'error'>('idle')
  // Кнопка сменяется ссылкой на список — фокус переводим на неё, а не в начало страницы.
  const link = useRef<HTMLAnchorElement>(null)
  useEffect(() => {
    if (state === 'done') link.current?.focus()
  }, [state])
  if (!session.data?.user) return null
  const add = async () => {
    setState('busy')
    try {
      await actions.addToShopping([slug])
      setState('done')
    } catch (error) {
      setState(shoppingError(error))
    }
  }
  return (
    <div className="flex flex-wrap items-center gap-x-2">
      {state === 'done' ? (
        <Link
          ref={link}
          to={localePath(language, '/shopping-list')}
          aria-label={`${t('personal.inShopping')}. ${t('personal.openShoppingListFor')}`}
          className="link text-success"
        >
          {t('personal.inShopping')}
        </Link>
      ) : (
        <button
          type="button"
          disabled={state === 'busy'}
          onClick={() => void add()}
          aria-label={t('personal.toShoppingFor', { name })}
          className="link disabled:opacity-50"
        >
          {t('personal.toShopping')}
        </button>
      )}
      <span role="status" className="text-warning">
        {state === 'full'
          ? t('personal.shoppingFull')
          : state === 'error'
            ? t('personal.saveError')
            : ''}
      </span>
    </div>
  )
}
