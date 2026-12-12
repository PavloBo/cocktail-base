import { useTranslation } from 'react-i18next'
import { Link, NavLink } from 'react-router'
import { useBar } from '../bar/barStore'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { LanguageSwitcher } from './LanguageSwitcher'
import { SearchBox } from './SearchBox'
import { ThemeSwitcher } from './ThemeSwitcher'

const NAV = [
  { path: '/cocktails', key: 'nav.cocktails' },
  { path: '/ingredients', key: 'nav.ingredients' },
  { path: '/bar', key: 'nav.bar' },
] as const

export function Header() {
  const { t } = useTranslation()
  const language = useLanguage()
  const bar = useBar()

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
          <ul className="flex gap-4">
            {NAV.map(({ path, key }) => (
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
        </div>
      </div>
    </header>
  )
}
