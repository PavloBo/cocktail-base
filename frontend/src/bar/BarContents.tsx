import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useIngredients } from '../api/catalog'
import { FallbackMark } from '../components/Badges'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { MAX_BAR_SIZE, useBar } from './barStore'

/** Что сейчас в баре: чипы с названиями, «очистить» с подтверждением и отменой. */
export function BarContents() {
  const { t } = useTranslation()
  const language = useLanguage()
  const bar = useBar()
  const [confirming, setConfirming] = useState(false)
  const [undo, setUndo] = useState<readonly string[] | null>(null)
  const names = useIngredients(
    { slug: bar.slugs, page_size: MAX_BAR_SIZE },
    { enabled: bar.slugs.length > 0 },
  )
  const items = names.data?.items ?? []
  // Без 18+ алкогольные ингредиенты бара API не отдаёт — показываем только их число.
  const hidden = names.data ? bar.slugs.length - items.length : 0

  return (
    <section
      aria-labelledby="bar-contents"
      className="rounded-2xl border border-border bg-surface p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="bar-contents" className="font-semibold">
          {t('bar.inBar')} <span className="text-muted">({bar.slugs.length})</span>
        </h2>
        {bar.slugs.length > 0 && !confirming && (
          <button type="button" className="link text-sm" onClick={() => setConfirming(true)}>
            {t('bar.clear')}
          </button>
        )}
      </div>

      {confirming && (
        <div
          role="alertdialog"
          aria-labelledby="bar-clear-question"
          className="mt-3 flex flex-wrap items-center gap-3 text-sm"
        >
          <span id="bar-clear-question">{t('bar.clearConfirm')}</span>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setUndo(bar.slugs)
              bar.clear()
              setConfirming(false)
            }}
          >
            {t('bar.clearYes')}
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => setConfirming(false)}>
            {t('bar.cancel')}
          </button>
        </div>
      )}

      {undo && bar.slugs.length === 0 && (
        <p role="status" className="mt-3 flex flex-wrap gap-x-3 text-sm text-muted">
          {t('bar.cleared')}
          <button
            type="button"
            className="link"
            onClick={() => {
              bar.restore(undo)
              setUndo(null)
            }}
          >
            {t('bar.undo')}
          </button>
        </p>
      )}

      {bar.slugs.length === 0 ? (
        !undo && <p className="mt-2 text-sm text-muted">{t('bar.empty')}</p>
      ) : (
        <ul className="mt-3 flex flex-wrap gap-2">
          {items.map((item) => (
            <li key={item.slug}>
              <span className="inline-flex items-center gap-1 rounded-full border border-border py-1 pr-1 pl-3 text-sm">
                <Link
                  to={localePath(language, `/ingredients/${item.slug}`)}
                  className="hover:text-accent"
                >
                  {item.name}
                </Link>
                <FallbackMark show={item.is_fallback} />
                <button
                  type="button"
                  onClick={() => bar.remove(item.slug)}
                  aria-label={t('bar.removeFromBar', { name: item.name })}
                  className="rounded-full p-0.5 text-muted hover:text-text"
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
        </ul>
      )}
      <p className="mt-3 text-xs text-muted">{t('bar.basicNote')}</p>
    </section>
  )
}
