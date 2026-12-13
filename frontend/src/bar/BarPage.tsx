import { useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { BarContents } from './BarContents'
import { BarWriteError } from './BarWriteError'
import { IngredientPicker } from './IngredientPicker'
import { MATCH_GROUPS as GROUPS } from './barStore'
import { MatchResults } from './MatchResults'

/** «Мой бар»: что есть дома → что из этого приготовить (SPEC §4.1, §4.9). */
export function BarPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('bar.title'))
  // Группа и страница результатов — в URL: «назад» возвращает к ним.
  const [params, setParams] = useSearchParams()
  const rawGroup = Number(params.get('group') ?? 0)
  const group = (GROUPS as readonly number[]).includes(rawGroup) ? rawGroup : 0
  const rawPage = Number(params.get('page'))
  const page = Number.isInteger(rawPage) && rawPage > 1 && rawPage <= 10_000 ? rawPage : 1
  const onChange = useCallback(
    (next: { group?: number; page?: number }, options?: { replace?: boolean }) => {
      const search = new URLSearchParams()
      const nextGroup = next.group ?? group
      const nextPage = next.page ?? page
      if (nextGroup) search.set('group', String(nextGroup))
      if (nextPage > 1) search.set('page', String(nextPage))
      setParams(search, { replace: options?.replace })
    },
    [group, page, setParams],
  )

  return (
    <div className="flex flex-col gap-6">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">{t('bar.title')}</h1>
        <p className="mt-2 text-muted">{t('bar.lead')}</p>
      </header>
      <BarWriteError />
      {/* Порядок в DOM — для узкого экрана: состав бара → результаты → выбор.
          На широком результаты справа во всю высоту. */}
      <div className="grid gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:grid-rows-[auto_1fr]">
        <div className="lg:col-start-1 lg:row-start-1">
          <BarContents />
        </div>
        <div className="lg:col-start-2 lg:row-span-2 lg:row-start-1">
          <MatchResults group={group} page={page} onChange={onChange} />
        </div>
        <div className="lg:col-start-1 lg:row-start-2">
          <IngredientPicker />
        </div>
      </div>
    </div>
  )
}
