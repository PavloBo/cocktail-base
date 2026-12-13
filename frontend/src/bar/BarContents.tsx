import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useAgeGate } from '../age-gate/context'
import { useIngredients } from '../api/catalog'
import { FallbackMark } from '../components/Badges'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { MAX_BAR_SIZE } from './barStore'
import { useBar } from './useBar'

type Focus = 'confirm' | 'clear' | 'undo' | 'heading' | null

/** Что сейчас в баре: чипы с названиями, «очистить» с подтверждением и отменой. */
export function BarContents() {
  const { t } = useTranslation()
  const language = useLanguage()
  const { includeAlcoholic } = useAgeGate()
  const bar = useBar()
  const [confirming, setConfirming] = useState(false)
  const [undo, setUndo] = useState<readonly string[] | null>(null)
  // Куда вернуть фокус после действия: кнопка, на которой он был, исчезает.
  // Ставится в обработчике, переводится после отрисовки.
  const pendingFocus = useRef<Focus>(null)
  const refs = {
    heading: useRef<HTMLHeadingElement>(null),
    clear: useRef<HTMLButtonElement>(null),
    confirm: useRef<HTMLButtonElement>(null),
    undo: useRef<HTMLButtonElement>(null),
  }
  useEffect(() => {
    const target = pendingFocus.current
    if (!target) return
    pendingFocus.current = null
    refs[target].current?.focus()
  })

  // Бар снова наполнили после очистки — «Вернуть» уже вернула бы устаревшее.
  if (undo && bar.slugs.length > 0) setUndo(null)

  const names = useIngredients(
    { slug: bar.slugs, page_size: MAX_BAR_SIZE },
    { enabled: bar.slugs.length > 0 },
  )
  const items = names.data?.items ?? []
  // Ответ для прежнего состава бара (keepPreviousData) не годится для подсчёта.
  const settled = names.data && !names.isPlaceholderData
  const missingCount = settled ? bar.slugs.length - items.length : 0
  // Без 18+ алкогольные API не отдаёт — показываем только их число. С 18+ всё, чего
  // нет в ответе, пропало из каталога (переименовано, удалено) — даём убрать.
  const hidden = includeAlcoholic ? 0 : missingCount
  const gone = includeAlcoholic ? missingCount : 0

  return (
    <section
      aria-labelledby="bar-contents"
      className="rounded-2xl border border-border bg-surface p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="bar-contents" ref={refs.heading} tabIndex={-1} className="font-semibold">
          {t('bar.inBar')} <span className="text-muted">({bar.slugs.length})</span>
        </h2>
        {bar.slugs.length > 0 && !confirming && (
          <button
            type="button"
            ref={refs.clear}
            className="link text-sm"
            onClick={() => {
              setConfirming(true)
              pendingFocus.current = 'confirm'
            }}
          >
            {t('bar.clear')}
          </button>
        )}
      </div>

      {confirming && (
        <div
          role="group"
          aria-labelledby="bar-clear-question"
          className="mt-3 flex flex-wrap items-center gap-3 text-sm"
        >
          <span id="bar-clear-question">{t('bar.clearConfirm')}</span>
          <button
            type="button"
            ref={refs.confirm}
            className="btn btn-primary"
            onClick={() => {
              setUndo(bar.slugs)
              bar.clear()
              setConfirming(false)
              pendingFocus.current = 'undo'
            }}
          >
            {t('bar.clearYes')}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              setConfirming(false)
              pendingFocus.current = 'clear'
            }}
          >
            {t('bar.cancel')}
          </button>
        </div>
      )}

      {/* Live-регион смонтирован всегда: вставленный вместе с текстом читается не везде. */}
      <div role="status" className="text-sm text-muted">
        {undo && bar.slugs.length === 0 && (
          <p className="mt-3 flex flex-wrap gap-x-3">
            {t('bar.cleared')}
            <button
              type="button"
              ref={refs.undo}
              className="link"
              onClick={() => {
                bar.restore(undo)
                setUndo(null)
                pendingFocus.current = 'heading'
              }}
            >
              {t('bar.undo')}
            </button>
          </p>
        )}
      </div>

      {bar.slugs.length === 0 ? (
        !undo && <p className="mt-2 text-sm text-muted">{t('bar.empty')}</p>
      ) : (
        <ul className="mt-3 flex flex-wrap gap-2">
          {items.map((item) => (
            <li key={item.slug}>
              <span className="inline-flex items-center gap-1 rounded-full border border-border py-0.5 pr-0.5 pl-3 text-sm">
                <Link
                  to={localePath(language, `/ingredients/${item.slug}`)}
                  className="hover:text-accent"
                >
                  {item.name}
                </Link>
                <FallbackMark show={item.is_fallback} />
                <button
                  type="button"
                  onClick={() => {
                    bar.remove(item.slug)
                    pendingFocus.current = 'heading'
                  }}
                  aria-label={t('bar.removeFromBar', { name: item.name })}
                  className="flex size-6 items-center justify-center rounded-full text-muted hover:text-text"
                >
                  <svg viewBox="0 0 20 20" className="size-4" aria-hidden="true">
                    <path
                      d="M5 5l10 10M15 5L5 15"
                      stroke="currentColor"
                      strokeWidth="1.8"
                      fill="none"
                    />
                  </svg>
                </button>
              </span>
            </li>
          ))}
          {hidden > 0 && (
            <li className="self-center text-sm text-muted">{t('bar.hidden', { count: hidden })}</li>
          )}
          {gone > 0 && (
            <li className="flex flex-wrap items-center gap-x-2 self-center text-sm text-muted">
              {t('bar.gone', { count: gone })}
              <button
                type="button"
                className="link"
                onClick={() => {
                  bar.restore(items.map((item) => item.slug))
                  pendingFocus.current = 'heading'
                }}
              >
                {t('bar.removeGone')}
              </button>
            </li>
          )}
        </ul>
      )}
      <p className="mt-3 text-xs text-muted">{t('bar.basicNote')}</p>
    </section>
  )
}
