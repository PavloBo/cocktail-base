import { useTranslation } from 'react-i18next'
import { pageWindow } from '../lib/pagination'

interface Props {
  page: number
  pageCount: number
  onChange: (page: number) => void
}

export function Pagination({ page, pageCount, onChange }: Props) {
  const { t } = useTranslation()
  if (pageCount <= 1) return null
  const button = 'min-w-9 rounded-full border border-border px-3 py-1.5 disabled:opacity-40'

  return (
    <nav
      aria-label={t('pagination.label')}
      className="mt-8 flex flex-wrap items-center justify-center gap-2"
    >
      <button
        type="button"
        className={button}
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
      >
        {t('pagination.prev')}
      </button>
      {pageWindow(page, pageCount).map((item, index) =>
        item === 'gap' ? (
          <span key={`gap-${index}`} className="px-1 text-muted" aria-hidden="true">
            …
          </span>
        ) : (
          <button
            key={item}
            type="button"
            onClick={() => onChange(item)}
            aria-current={item === page ? 'page' : undefined}
            aria-label={t('pagination.page', { page: item, total: pageCount })}
            className={`${button} ${item === page ? 'border-accent bg-accent text-on-accent' : ''}`}
          >
            {item}
          </button>
        ),
      )}
      <button
        type="button"
        className={button}
        disabled={page >= pageCount}
        onClick={() => onChange(page + 1)}
      >
        {t('pagination.next')}
      </button>
    </nav>
  )
}
