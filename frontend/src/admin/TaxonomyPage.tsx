import { INPUT_CLASS } from '../account/Form'
import { useId, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import {
  ADMIN_LOCALES,
  adminApi,
  TAG_KINDS,
  useAdminCategories,
  useAdminMutation,
  useAdminTags,
  type AdminCategory,
  type AdminLocale,
  type AdminTag,
} from './api'
import { AdminError, ConfirmDelete, PageTitle } from './ui'

type Kind = 'categories' | 'tags'
type Row = AdminCategory | AdminTag

interface Draft {
  slug: string
  extra: string // sort_order категории или kind тега
  names: Record<AdminLocale, string>
}

function toDraft(kind: Kind, row: Row | null): Draft {
  return {
    slug: row?.slug ?? '',
    extra:
      kind === 'categories'
        ? String((row as AdminCategory | null)?.sort_order ?? 0)
        : ((row as AdminTag | null)?.kind ?? 'flavor'),
    names: Object.fromEntries(
      ADMIN_LOCALES.map((locale) => [locale, row?.translations[locale] ?? '']),
    ) as Draft['names'],
  }
}

/** Одна категория или тег: правка на месте, «Сохранить» и «Удалить». */
function RowForm({
  kind,
  row,
  onCreated,
}: {
  kind: Kind
  row: Row | null
  onCreated?: () => void
}) {
  const { t } = useTranslation()
  const id = useId()
  const [draft, setDraft] = useState(() => toDraft(kind, row))
  const save = useAdminMutation(adminApi.saveTaxonomy)
  const remove = useAdminMutation(adminApi.deleteTaxonomy)
  const count = row ? ('ingredient_count' in row ? row.ingredient_count : row.cocktail_count) : null

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const translations = Object.fromEntries(
      ADMIN_LOCALES.filter((locale) => draft.names[locale].trim()).map((locale) => [
        locale,
        draft.names[locale].trim(),
      ]),
    )
    const body =
      kind === 'categories'
        ? { slug: draft.slug.trim(), sort_order: Number(draft.extra) || 0, translations }
        : { slug: draft.slug.trim(), kind: draft.extra as AdminTag['kind'], translations }
    save.mutate(
      { kind, id: row?.id ?? null, body },
      {
        onSuccess: () => {
          if (!row) {
            setDraft(toDraft(kind, null))
            onCreated?.()
          }
        },
      },
    )
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={row ? row.slug : t('admin.taxonomy.new')}
      className="flex flex-col gap-2 rounded-2xl border border-border p-3"
    >
      <div className="grid gap-2 sm:grid-cols-[1fr_8rem_repeat(3,1fr)]">
        <input
          aria-label="slug"
          className={`${INPUT_CLASS} font-mono text-sm`}
          value={draft.slug}
          maxLength={64}
          placeholder="slug"
          onChange={(event) => setDraft({ ...draft, slug: event.target.value })}
        />
        {kind === 'categories' ? (
          <input
            aria-label={t('admin.taxonomy.sortOrder')}
            className={INPUT_CLASS}
            inputMode="numeric"
            value={draft.extra}
            onChange={(event) => setDraft({ ...draft, extra: event.target.value })}
          />
        ) : (
          <select
            aria-label={t('admin.taxonomy.kind')}
            className={INPUT_CLASS}
            value={draft.extra}
            onChange={(event) => setDraft({ ...draft, extra: event.target.value })}
          >
            {TAG_KINDS.map((kindName) => (
              <option key={kindName} value={kindName}>
                {t(`admin.taxonomy.kinds.${kindName}`)}
              </option>
            ))}
          </select>
        )}
        {ADMIN_LOCALES.map((locale) => (
          <input
            key={locale}
            id={`${id}-${locale}`}
            aria-label={`${t('admin.name')} (${locale})`}
            placeholder={locale}
            className={INPUT_CLASS}
            maxLength={kind === 'tags' ? 64 : 100}
            value={draft.names[locale]}
            onChange={(event) =>
              setDraft({ ...draft, names: { ...draft.names, [locale]: event.target.value } })
            }
          />
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="submit"
          className="btn btn-primary px-3 py-1 text-sm"
          disabled={save.isPending}
        >
          {row ? t('admin.save') : t('admin.add')}
        </button>
        {count != null && (
          <span className="text-sm text-muted">
            {t(kind === 'categories' ? 'admin.ingredients.count' : 'admin.cocktails.count', {
              count,
            })}
          </span>
        )}
        {row && (
          <span className="ml-auto">
            <ConfirmDelete
              pending={remove.isPending}
              onConfirm={() => remove.mutate({ kind, id: row.id })}
            />
          </span>
        )}
      </div>
      <AdminError error={save.error ?? remove.error} />
    </form>
  )
}

function TaxonomyPage({ kind }: { kind: Kind }) {
  const { t } = useTranslation()
  const categories = useAdminCategories()
  const tags = useAdminTags()
  const list = kind === 'categories' ? categories : tags
  const rows: Row[] = list.data ?? []

  return (
    <div className="flex flex-col gap-4">
      <PageTitle>{t(`admin.sections.${kind}`)}</PageTitle>
      <p className="text-sm text-muted">{t(`admin.taxonomy.${kind}Hint`)}</p>
      <h2 className="text-lg font-semibold">{t('admin.taxonomy.new')}</h2>
      <RowForm kind={kind} row={null} />
      <AdminError error={list.error} />
      {rows.map((row) => (
        // key с updated-данными не нужен: после сохранения строка хранит введённое.
        <RowForm key={row.id} kind={kind} row={row} />
      ))}
    </div>
  )
}

export const CategoriesPage = () => <TaxonomyPage kind="categories" />
export const TagsPage = () => <TaxonomyPage kind="tags" />
