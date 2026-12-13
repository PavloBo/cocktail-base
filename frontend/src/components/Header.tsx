import { useTranslation } from 'react-i18next'
import { Link, NavLink, useLocation } from 'react-router'
import { useSession } from '../auth/session'
import { useBar } from '../bar/useBar'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { LanguageSwitcher } from './LanguageSwitcher'
import { SearchBox } from './SearchBox'
import { ThemeSwitcher } from './ThemeSwitcher'

const NAV = [
  { path: '/cocktails', key: 'nav.cocktails' },
  { path: '/ingredients', key: 'nav.ingredients' },
  { path: '/bar', key: 'nav.bar' },
] as const
/** Только для вошедших. */
const PERSONAL_NAV = [
  { path: '/favorites', key: 'nav.favorites' },
  { path: '/shopping-list', key: 'nav.shopping' },
  { path: '/my-recipes', key: 'nav.myRecipes' },
] as const
/** Только администраторам: остальные о разделе не знают (и получают 404). */
const ADMIN_NAV = [{ path: '/admin', key: 'nav.admin' }] as const

export function Header() {
  const { t } = useTranslation()
  const language = useLanguage()
  const bar = useBar()
  const session = useSession()
  const user = session.data?.user
  const { pathname, search } = useLocation()

  return (
    <header className="border-b border-border bg-surface/80 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3">
        <Link to={localePath(language)} className="text-xl font-semibold tracking-tight">
          {t('site.name')}
        </Link>
        <div className="order-last w-full md:hidden">
          <SearchBox />
        </div>
        <nav aria-label={t('nav.label')} className="w-full sm:w-auto">
          <ul className="flex flex-wrap gap-x-4 gap-y-1">
            {[
              ...NAV,
              ...(user ? PERSONAL_NAV : []),
              ...(user?.role === 'admin' ? ADMIN_NAV : []),
            ].map(({ path, key }) => (
              <li key={path}>
                <NavLink
                  to={localePath(language, path)}
                  className={({ isActive }) =>
                    isActive ? 'font-medium text-accent' : 'text-muted hover:text-text'
                  }
                >
                  {t(key)}
                  {path === '/bar' && bar.slugs.length > 0 && (
                    <>
                      <span
                        aria-hidden="true"
                        className="ml-1.5 rounded-full bg-border/70 px-1.5 py-0.5 text-xs text-text tabular-nums"
                      >
                        {bar.slugs.length}
                      </span>
                      <span className="sr-only">
                        {' '}
                        ({t('nav.barCount', { count: bar.slugs.length })})
                      </span>
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <div className="hidden w-56 md:block">
            <SearchBox />
          </div>
          <LanguageSwitcher />
          <ThemeSwitcher />
          {/* Пока сессия неизвестна — ничего: не мигаем «Войти» у вошедшего. */}
          {session.isSuccess &&
            (user ? (
              <NavLink
                to={localePath(language, '/profile')}
                className={({ isActive }) =>
                  `max-w-40 truncate text-sm ${isActive ? 'font-medium text-accent' : 'text-muted hover:text-text'}`
                }
                title={user.email}
              >
                {user.display_name || t('nav.account')}
              </NavLink>
            ) : (
              <Link
                to={localePath(
                  language,
                  pathname.endsWith('/login')
                    ? '/login'
                    : `/login?next=${encodeURIComponent(pathname + search)}`,
                )}
                className="btn btn-secondary px-3 py-1 text-sm"
              >
                {t('nav.login')}
              </Link>
            ))}
        </div>
      </div>
    </header>
  )
}
