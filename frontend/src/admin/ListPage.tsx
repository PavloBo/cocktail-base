import { INPUT_CLASS } from '../account/Form'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useAdminList } from './api'
import { AdminError, PageTitle, TranslationBadges } from './ui'

const PAGE_SIZE = 50

/** Список публичных коктейлей или ингредиентов: поиск, страницы, состояние переводов. */
function ListPage({ entity }: { entity: 'cocktails' | 'ingredients' }) {
  const { t } = useTranslation()
  const language = useLanguage()
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const page = Math.max(1, Number(params.get('page')) || 1)
  const list = useAdminList(entity, { q, page, pageSize: PAGE_SIZE })
  const pages = list.data ? Math.max(1, Math.ceil(list.data.total / PAGE_SIZE)) : 1

  const go = (next: { q?: string; page?: number }) => {
    const search = new URLSearchParams()
    const nextQ = next.q ?? q
    if (nextQ) search.set('q', nextQ)
    if ((next.page ?? 1) > 1) search.set('page', String(next.page))
    setParams(search, { replace: true })
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageTitle>{t(`admin.sections.${entity}`)}</PageTitle>
        <Link to={localePath(language, `/admin/${entity}/new`)} className="btn btn-primary">
          {t(`admin.${entity}.new`)}
        </Link>
      </div>
      <input
        type="search"
        className={INPUT_CLASS}
        aria-label={t('admin.search')}
        placeholder={t('admin.search')}
        maxLength={100}
        value={q}
        onChange={(event) => go({ q: event.target.value })}
      />
      <AdminError error={list.error} />
      {list.data && (
        <>
          <p className="text-sm text-muted">{t('admin.total', { count: list.data.total })}</p>
          <table className="w-full text-left text-sm">
            <thead className="text-muted">
              <tr>
                <th className="py-2 font-medium">{t('admin.name')}</th>
                <th className="py-2 font-medium">slug</th>
                <th className="py-2 font-medium">{t('admin.translations')}</th>
              </tr>
            </thead>
            <tbody>
              {list.data.items.map((item) => (
                <tr key={item.id} className="border-t border-border">
                  <td className="py-2">
                    <Link to={localePath(language, `/admin/${entity}/${item.id}`)} className="link">
                      {item.name}
                    </Link>
                    {item.is_alcoholic && (
                      <span className="ml-2 text-xs text-muted">{t('admin.alcoholic')}</span>
                    )}
                  </td>
                  <td className="py-2 font-mono text-xs text-muted">{item.slug}</td>
                  <td className="py-2">
                    <TranslationBadges states={item.translations} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {pages > 1 && (
            <div className="flex items-center gap-3">
              <button
                type="button"
                className="btn btn-secondary px-3 py-1 text-sm"
                disabled={page <= 1}
                onClick={() => go({ page: page - 1 })}
              >
                {t('admin.prev')}
              </button>
              <span className="text-sm text-muted">
                {page} / {pages}
              </span>
              <button
                type="button"
                className="btn btn-secondary px-3 py-1 text-sm"
                disabled={page >= pages}
                onClick={() => go({ page: page + 1 })}
              >
                {t('admin.next')}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

export const CocktailListPage = () => <ListPage entity="cocktails" />
export const IngredientListPage = () => <ListPage entity="ingredients" />
