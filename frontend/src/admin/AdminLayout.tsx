import { useTranslation } from 'react-i18next'
import { NavLink, Outlet } from 'react-router'
import { useSession } from '../auth/session'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { useDocumentTitle } from '../lib/useDocumentTitle'
import { NotFoundPage } from '../pages/NotFoundPage'

const SECTIONS = [
  'cocktails',
  'ingredients',
  'categories',
  'tags',
  'substitutions',
  'translations',
  'import',
  'users',
  'analytics',
] as const

/**
 * Админка (SPEC §2): только для роли admin. Остальным — обычная 404, как будто
 * раздела нет; сервер всё равно проверяет роль на каждом запросе.
 */
export function AdminLayout() {
  const { t } = useTranslation()
  const session = useSession()

  if (session.isPending) return <p className="text-muted">{t('common.loading')}</p>
  // Не-админу — обычная 404, и заголовок вкладки тоже от неё.
  if (session.data?.user?.role !== 'admin') return <NotFoundPage />
  return <AdminShell />
}

function AdminShell() {
  const { t } = useTranslation()
  const language = useLanguage()
  useDocumentTitle(t('admin.title'))

  return (
    <div className="flex flex-col gap-6 md:flex-row">
      <nav aria-label={t('admin.title')} className="md:w-48 md:shrink-0">
        <p className="mb-2 text-sm font-semibold text-muted uppercase">{t('admin.title')}</p>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 md:flex-col">
          {SECTIONS.map((section) => (
            <li key={section}>
              <NavLink
                to={localePath(language, `/admin/${section}`)}
                className={({ isActive }) =>
                  isActive ? 'font-medium text-accent' : 'text-muted hover:text-text'
                }
              >
                {t(`admin.sections.${section}`)}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className="min-w-0 flex-1">
        <Outlet />
      </div>
    </div>
  )
}
