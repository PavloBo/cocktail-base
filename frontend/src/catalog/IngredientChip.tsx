import { useTranslation } from 'react-i18next'
import { useIngredient } from '../api/catalog'

/** Выбранный ингредиент-фильтр. Название берём из карточки; без 18+ — просто slug. */
export function IngredientChip({ slug, onRemove }: { slug: string; onRemove: () => void }) {
  const { t } = useTranslation()
  const ingredient = useIngredient(slug)
  const name = ingredient.data?.name ?? slug
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-accent py-1 pr-1 pl-3 text-sm">
      {name}
      <button
        type="button"
        onClick={onRemove}
        aria-label={t('catalog.removeFilter', { name })}
        className="rounded-full p-0.5 text-muted hover:text-text"
      >
        <svg viewBox="0 0 20 20" className="size-4" aria-hidden="true">
          <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="1.8" fill="none" />
        </svg>
      </button>
    </span>
  )
}
