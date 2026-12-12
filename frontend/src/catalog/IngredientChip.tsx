import { useTranslation } from 'react-i18next'

/** Выбранный ингредиент-фильтр. Без названия (не загрузилось, скрыто без 18+) — slug. */
export function IngredientChip({
  slug,
  name,
  onRemove,
}: {
  slug: string
  name: string | undefined
  onRemove: () => void
}) {
  const { t } = useTranslation()
  const label = name ?? slug
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-accent py-1 pr-1 pl-3 text-sm">
      {label}
      <button
        type="button"
        onClick={onRemove}
        aria-label={t('catalog.removeFilter', { name: label })}
        className="rounded-full p-0.5 text-muted hover:text-text"
      >
        <svg viewBox="0 0 20 20" className="size-4" aria-hidden="true">
          <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="1.8" fill="none" />
        </svg>
      </button>
    </span>
  )
}
