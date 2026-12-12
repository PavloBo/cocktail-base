import { useId, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useAgeGate } from '../age-gate/context'
import { useGlasses, useMethods, useTags } from '../api/catalog'
import type { TagKind } from '../api/types'
import { STRENGTHS, toggle, type CatalogFilters } from './filters'

interface Props {
  filters: CatalogFilters
  onChange: (next: Partial<CatalogFilters>) => void
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="border-t border-border pt-4">
      <legend className="float-left mb-2 w-full text-sm font-semibold">{title}</legend>
      <div className="clear-both flex flex-wrap gap-2">{children}</div>
    </fieldset>
  )
}

/** Чип-переключатель на основе настоящего чекбокса/радио — работает с клавиатуры. */
function Chip({
  type,
  name,
  checked,
  onChange,
  children,
}: {
  type: 'checkbox' | 'radio'
  name: string
  checked: boolean
  onChange: () => void
  children: ReactNode
}) {
  return (
    <label
      className={`cursor-pointer rounded-full border px-3 py-1 text-sm has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-accent ${
        checked ? 'border-accent bg-accent text-on-accent' : 'border-border hover:border-muted'
      }`}
    >
      <input type={type} name={name} checked={checked} onChange={onChange} className="sr-only" />
      {children}
    </label>
  )
}

const TAG_KINDS: TagKind[] = ['flavor', 'occasion', 'style']

export function FilterPanel({ filters, onChange }: Props) {
  const { t } = useTranslation()
  const id = useId()
  const { status, includeAlcoholic, requestConfirmation } = useAgeGate()
  const tags = useTags()
  const glasses = useGlasses()
  const methods = useMethods()

  const setAlcoholic = (value: boolean | null) => {
    // «Только алкогольные» — обращение к алкогольному контенту: спрашиваем возраст.
    if (value === true && status !== 'confirmed') requestConfirmation()
    onChange({ alcoholic: value })
  }

  return (
    <div className="flex flex-col gap-4">
      <Group title={t('catalog.alcohol')}>
        {(
          [
            [null, 'catalog.alcoholAll'],
            [false, 'catalog.alcoholNo'],
            [true, 'catalog.alcoholYes'],
          ] as const
        ).map(([value, key]) => (
          <Chip
            key={key}
            type="radio"
            name={`${id}-alcohol`}
            checked={filters.alcoholic === value}
            onChange={() => setAlcoholic(value)}
          >
            {t(key)}
          </Chip>
        ))}
      </Group>

      {/* Крепость — только про алкогольные: без 18+ и для «Безалкогольных» прячем. */}
      {(filters.strength !== null || (includeAlcoholic && filters.alcoholic !== false)) && (
        <Group title={t('catalog.strength')}>
          <Chip
            type="radio"
            name={`${id}-strength`}
            checked={filters.strength === null}
            onChange={() => onChange({ strength: null })}
          >
            {t('catalog.strengthAny')}
          </Chip>
          {STRENGTHS.map((strength) => (
            <Chip
              key={strength}
              type="radio"
              name={`${id}-strength`}
              checked={filters.strength === strength}
              onChange={() => onChange({ strength })}
            >
              {t(
                `catalog.strength${strength[0].toUpperCase()}${strength.slice(1)}` as 'catalog.strengthLight',
              )}
            </Chip>
          ))}
        </Group>
      )}

      {TAG_KINDS.map((kind) => {
        const items = (tags.data ?? []).filter((tag) => tag.kind === kind)
        if (items.length === 0) return null
        return (
          <Group key={kind} title={t(`catalog.${kind}`)}>
            {items.map((tag) => (
              <Chip
                key={tag.slug}
                type="checkbox"
                name={`${id}-tag`}
                checked={filters.tags.includes(tag.slug)}
                onChange={() => onChange({ tags: toggle(filters.tags, tag.slug) })}
              >
                {tag.name}
              </Chip>
            ))}
          </Group>
        )
      })}

      <Group title={t('catalog.difficulty')}>
        {[1, 2, 3].map((level) => (
          <Chip
            key={level}
            type="checkbox"
            name={`${id}-difficulty`}
            checked={filters.difficulties.includes(level)}
            onChange={() => onChange({ difficulties: toggle(filters.difficulties, level) })}
          >
            {t(`difficulty.${level}` as 'difficulty.1')}
          </Chip>
        ))}
      </Group>

      {[
        { title: t('catalog.method'), data: methods.data, key: 'methods' as const },
        { title: t('catalog.glass'), data: glasses.data, key: 'glasses' as const },
      ].map(({ title, data, key }) => {
        // Показываем только то, что встречается (и выбранное, даже если сейчас пусто).
        const items = (data ?? []).filter(
          (item) => item.cocktail_count > 0 || filters[key].includes(item.slug),
        )
        if (items.length === 0) return null
        return (
          <Group key={key} title={title}>
            {items.map((item) => (
              <Chip
                key={item.slug}
                type="checkbox"
                name={`${id}-${key}`}
                checked={filters[key].includes(item.slug)}
                onChange={() => onChange({ [key]: toggle(filters[key], item.slug) })}
              >
                {item.name}
              </Chip>
            ))}
          </Group>
        )
      })}
    </div>
  )
}
