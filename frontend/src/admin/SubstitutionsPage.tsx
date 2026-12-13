import { INPUT_CLASS } from '../account/Form'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import {
  ADMIN_LOCALES,
  adminApi,
  useAdminMutation,
  useAdminSubstitutions,
  type AdminLocale,
  type AdminSubstitution,
} from './api'
import { AdminError, ConfirmDelete, PageTitle } from './ui'

const emptyNotes = (): Record<AdminLocale, string> => ({ en: '', ru: '', uk: '' })

function SubstitutionForm({
  initial,
  defaultIngredient = '',
}: {
  initial: AdminSubstitution | null
  defaultIngredient?: string
}) {
  const { t } = useTranslation()
  const [ingredient, setIngredient] = useState(initial?.ingredient ?? defaultIngredient)
  const [substitute, setSubstitute] = useState(initial?.substitute ?? '')
  const [notes, setNotes] = useState({ ...emptyNotes(), ...initial?.notes })
  const save = useAdminMutation(adminApi.saveSubstitution)
  const remove = useAdminMutation(adminApi.deleteSubstitution)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    save.mutate(
      { ingredient: ingredient.trim(), substitute: substitute.trim(), notes },
      {
        onSuccess: () => {
          if (!initial) {
            setSubstitute('')
            setNotes(emptyNotes())
          }
        },
      },
    )
  }

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={
        initial ? `${initial.ingredient} → ${initial.substitute}` : t('admin.substitutions.new')
      }
      className="flex flex-col gap-2 rounded-2xl border border-border p-3"
    >
      {initial ? (
        <p className="font-medium">
          {initial.ingredient_name} → {initial.substitute_name}
          <span className="ml-2 font-mono text-xs text-muted">
            {initial.ingredient} → {initial.substitute}
          </span>
        </p>
      ) : (
        <div className="grid gap-2 sm:grid-cols-2">
          <input
            aria-label={t('admin.substitutions.ingredient')}
            placeholder={t('admin.substitutions.ingredient')}
            className={`${INPUT_CLASS} font-mono text-sm`}
            value={ingredient}
            maxLength={100}
            onChange={(event) => setIngredient(event.target.value)}
          />
          <input
            aria-label={t('admin.substitutions.substitute')}
            placeholder={t('admin.substitutions.substitute')}
            className={`${INPUT_CLASS} font-mono text-sm`}
            value={substitute}
            maxLength={100}
            onChange={(event) => setSubstitute(event.target.value)}
          />
        </div>
      )}
      <div className="grid gap-2 sm:grid-cols-3">
        {ADMIN_LOCALES.map((locale) => (
          <input
            key={locale}
            aria-label={`${t('admin.substitutions.note')} (${locale})`}
            placeholder={`${t('admin.substitutions.note')} (${locale})`}
            className={INPUT_CLASS}
            maxLength={300}
            value={notes[locale]}
            onChange={(event) => setNotes({ ...notes, [locale]: event.target.value })}
          />
        ))}
      </div>
      <div className="flex items-center gap-3">
        <button
          type="submit"
          className="btn btn-primary px-3 py-1 text-sm"
          disabled={save.isPending}
        >
          {initial ? t('admin.save') : t('admin.add')}
        </button>
        {initial && (
          <span className="ml-auto">
            <ConfirmDelete
              pending={remove.isPending}
              onConfirm={() =>
                remove.mutate({ ingredient: initial.ingredient, substitute: initial.substitute })
              }
            />
          </span>
        )}
      </div>
      <AdminError error={save.error ?? remove.error} />
    </form>
  )
}

export function SubstitutionsPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const filter = params.get('ingredient') ?? ''
  const [typed, setTyped] = useState(filter)
  const list = useAdminSubstitutions(filter)

  return (
    <div className="flex flex-col gap-4">
      <PageTitle>{t('admin.sections.substitutions')}</PageTitle>
      <p className="text-sm text-muted">{t('admin.substitutions.hint')}</p>
      <SubstitutionForm key={filter} initial={null} defaultIngredient={filter} />
      {/* Фильтр — точный slug ингредиента, поэтому применяется по кнопке, а не на каждую букву. */}
      <form
        role="search"
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          const value = typed.trim()
          setParams(value ? { ingredient: value } : {}, { replace: true })
        }}
      >
        <input
          type="search"
          className={`${INPUT_CLASS} font-mono text-sm`}
          aria-label={t('admin.substitutions.filter')}
          placeholder={t('admin.substitutions.filter')}
          value={typed}
          maxLength={100}
          onChange={(event) => setTyped(event.target.value)}
        />
        <button type="submit" className="btn btn-secondary">
          {t('admin.show')}
        </button>
      </form>
      <AdminError error={list.error} />
      {list.data?.length === 0 && <p className="text-muted">{t('admin.empty')}</p>}
      {list.data?.map((item) => (
        <SubstitutionForm key={`${item.ingredient}/${item.substitute}`} initial={item} />
      ))}
    </div>
  )
}
