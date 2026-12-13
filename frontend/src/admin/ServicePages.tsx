import { INPUT_CLASS } from '../account/Form'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { useUser } from '../auth/session'
import { localePath, useLanguage } from '../i18n/useLanguage'
import {
  ADMIN_LOCALES,
  adminApi,
  useAdminMutation,
  useAdminUsers,
  useImportStatus,
  useTranslationQueue,
  type AdminLocale,
  type AdminUser,
} from './api'
import { useDebounced } from '../lib/useDebounced'
import { AdminError, PageTitle } from './ui'

/** Очередь переводов: чего нет на языке или что не проверено. */
export function TranslationsPage() {
  const { t } = useTranslation()
  const language = useLanguage()
  const [entity, setEntity] = useState<'cocktail' | 'ingredient'>('cocktail')
  const [locale, setLocale] = useState<AdminLocale>('ru')
  const [state, setState] = useState<'' | 'missing' | 'draft'>('')
  const [page, setPage] = useState(1)
  const queue = useTranslationQueue({ entity, locale, state, page })
  const pages = queue.data ? Math.max(1, Math.ceil(queue.data.total / queue.data.page_size)) : 1

  return (
    <div className="flex flex-col gap-4">
      <PageTitle>{t('admin.sections.translations')}</PageTitle>
      <p className="text-sm text-muted">{t('admin.translationsHint')}</p>
      <div className="flex flex-wrap gap-3">
        <select
          aria-label={t('admin.entity')}
          className={`${INPUT_CLASS} w-auto`}
          value={entity}
          onChange={(event) => {
            setEntity(event.target.value as typeof entity)
            setPage(1)
          }}
        >
          <option value="cocktail">{t('admin.sections.cocktails')}</option>
          <option value="ingredient">{t('admin.sections.ingredients')}</option>
        </select>
        <select
          aria-label={t('admin.locale')}
          className={`${INPUT_CLASS} w-auto`}
          value={locale}
          onChange={(event) => {
            setLocale(event.target.value as AdminLocale)
            setPage(1)
          }}
        >
          {ADMIN_LOCALES.map((code) => (
            <option key={code} value={code}>
              {t(`admin.locales.${code}`)}
            </option>
          ))}
        </select>
        <select
          aria-label={t('admin.state')}
          className={`${INPUT_CLASS} w-auto`}
          value={state}
          onChange={(event) => {
            setState(event.target.value as typeof state)
            setPage(1)
          }}
        >
          <option value="">{t('admin.translationState.any')}</option>
          <option value="missing">{t('admin.translationState.missing')}</option>
          <option value="draft">{t('admin.translationState.draft')}</option>
        </select>
      </div>
      <AdminError error={queue.error} />
      {queue.data && (
        <>
          <p className="text-sm text-muted">{t('admin.total', { count: queue.data.total })}</p>
          <ul className="flex flex-col divide-y divide-border">
            {queue.data.items.map((item) => (
              <li
                key={`${item.entity}-${item.id}`}
                className="flex flex-wrap items-baseline gap-x-3 py-2"
              >
                <Link
                  to={localePath(language, `/admin/${item.entity}s/${item.id}`)}
                  className="link"
                >
                  {item.source_name}
                </Link>
                <span className="text-sm text-muted">
                  {item.name ?? '—'} · {t(`admin.translationState.${item.state}`)}
                </span>
              </li>
            ))}
          </ul>
          {pages > 1 && (
            <div className="flex items-center gap-3">
              <button
                type="button"
                className="btn btn-secondary px-3 py-1 text-sm"
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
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
                onClick={() => setPage(page + 1)}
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

/** Импорт TheCocktailDB: запуск в фоне и отчёт последнего запуска. */
export function ImportPage() {
  const { t, i18n } = useTranslation()
  const status = useImportStatus()
  const start = useAdminMutation(adminApi.startImport)
  const state = status.data?.state ?? 'idle'
  const time = (value: string | null) =>
    value ? new Date(value).toLocaleString(i18n.language) : '—'

  return (
    <div className="flex flex-col gap-4">
      <PageTitle>{t('admin.sections.import')}</PageTitle>
      <p className="text-sm text-muted">{t('admin.import.hint')}</p>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn btn-primary"
          disabled={state === 'running' || start.isPending}
          onClick={() => start.mutate()}
        >
          {t('admin.import.start')}
        </button>
        <p role="status" className="text-sm">
          {t(`admin.import.states.${state}`)}
        </p>
      </div>
      <AdminError error={start.error ?? status.error} />
      {status.data?.started_at && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-muted">{t('admin.import.started')}</dt>
          <dd>{time(status.data.started_at)}</dd>
          <dt className="text-muted">{t('admin.import.finished')}</dt>
          <dd>{time(status.data.finished_at)}</dd>
        </dl>
      )}
      {status.data?.summary && (
        <pre className="overflow-x-auto rounded-xl border border-border p-3 text-xs">
          {status.data.summary}
        </pre>
      )}
    </div>
  )
}

/**
 * Роль пользователя: смена — в два шага («Сделать администратором» → «Да»), чтобы
 * случайное нажатие не раздало и не отняло права. Свою роль менять нельзя.
 */
function RoleCell({
  user,
  isMe,
  pending,
  onChange,
}: {
  user: AdminUser
  isMe: boolean
  pending: boolean
  onChange: (role: AdminUser['role']) => void
}) {
  const { t } = useTranslation()
  const [asking, setAsking] = useState(false)
  const next = user.role === 'admin' ? 'user' : 'admin'
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span>{t(`admin.users.roles.${user.role}`)}</span>
      {isMe ? (
        <span className="text-xs text-muted">{t('admin.users.you')}</span>
      ) : asking ? (
        <>
          <span className="text-sm">
            {t(next === 'admin' ? 'admin.users.confirmGrant' : 'admin.users.confirmRevoke', {
              email: user.email,
            })}
          </span>
          <button
            type="button"
            className="btn btn-primary px-3 py-1 text-sm"
            disabled={pending}
            onClick={() => {
              onChange(next)
              setAsking(false)
            }}
          >
            {t('admin.users.confirm')}
          </button>
          <button
            type="button"
            className="btn btn-secondary px-3 py-1 text-sm"
            onClick={() => setAsking(false)}
          >
            {t('admin.cancel')}
          </button>
        </>
      ) : (
        <button
          type="button"
          className="link text-sm"
          aria-label={`${t(next === 'admin' ? 'admin.users.grant' : 'admin.users.revoke')}: ${user.email}`}
          onClick={() => setAsking(true)}
        >
          {t(next === 'admin' ? 'admin.users.grant' : 'admin.users.revoke')}
        </button>
      )}
    </div>
  )
}

/** Пользователи: поиск и смена роли (свою — нельзя). */
export function UsersPage() {
  const { t, i18n } = useTranslation()
  const me = useUser()
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  // Поиск — после паузы в наборе, а не запросом на каждую букву.
  const users = useAdminUsers(useDebounced(q.trim(), 250), page)
  const setRole = useAdminMutation(adminApi.setRole)
  const pages = users.data ? Math.max(1, Math.ceil(users.data.total / users.data.page_size)) : 1

  return (
    <div className="flex flex-col gap-4">
      <PageTitle>{t('admin.sections.users')}</PageTitle>
      <input
        type="search"
        className={INPUT_CLASS}
        aria-label={t('admin.search')}
        placeholder={t('admin.search')}
        maxLength={100}
        value={q}
        onChange={(event) => {
          setQ(event.target.value)
          setPage(1)
        }}
      />
      <AdminError error={users.error ?? setRole.error} />
      {users.data && (
        <table className="w-full text-left text-sm">
          <thead className="text-muted">
            <tr>
              <th className="py-2 font-medium">Email</th>
              <th className="py-2 font-medium">{t('admin.users.registered')}</th>
              <th className="py-2 font-medium">{t('admin.users.role')}</th>
            </tr>
          </thead>
          <tbody>
            {users.data.items.map((user) => (
              <tr key={user.id} className="border-t border-border">
                <td className="py-2">
                  {user.email}
                  {user.display_name && (
                    <span className="ml-2 text-muted">{user.display_name}</span>
                  )}
                  {!user.email_verified && (
                    <span className="ml-2 text-xs text-warning">{t('admin.users.unverified')}</span>
                  )}
                </td>
                <td className="py-2 text-muted">
                  {new Date(user.created_at).toLocaleDateString(i18n.language)}
                </td>
                <td className="py-2">
                  <RoleCell
                    user={user}
                    isMe={user.id === me?.id}
                    pending={setRole.isPending}
                    onChange={(role) => setRole.mutate({ id: user.id, role })}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {pages > 1 && (
        <div className="flex items-center gap-3">
          <button
            type="button"
            className="btn btn-secondary px-3 py-1 text-sm"
            disabled={page <= 1}
            onClick={() => setPage(page - 1)}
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
            onClick={() => setPage(page + 1)}
          >
            {t('admin.next')}
          </button>
        </div>
      )}
    </div>
  )
}
