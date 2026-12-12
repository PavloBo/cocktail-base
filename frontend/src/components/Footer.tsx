import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { localePath, useLanguage } from '../i18n/useLanguage'

export function Footer() {
  const { t } = useTranslation()
  const language = useLanguage()

  return (
    <footer className="mt-16 border-t border-border text-sm text-muted">
      <div className="mx-auto flex max-w-6xl flex-col gap-3 px-4 py-8">
        <p>{t('footer.disclaimer')}</p>
        <p className="flex flex-wrap gap-x-6 gap-y-2">
          <span>
            {t('footer.dataSource')}{' '}
            <a
              href="https://www.thecocktaildb.com/"
              target="_blank"
              rel="noopener noreferrer"
              className="link"
            >
              TheCocktailDB
            </a>
          </span>
          <Link to={localePath(language, '/about')} className="link">
            {t('footer.about')}
          </Link>
        </p>
      </div>
    </footer>
  )
}
