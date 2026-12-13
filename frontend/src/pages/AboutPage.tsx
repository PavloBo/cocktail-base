import { useTranslation } from 'react-i18next'
import { useDocumentTitle } from '../lib/useDocumentTitle'

export function AboutPage() {
  const { t } = useTranslation()
  useDocumentTitle(t('about.title'))

  return (
    <article className="prose-sections mx-auto max-w-2xl">
      <h1 className="text-3xl font-semibold tracking-tight">{t('about.title')}</h1>
      <section>
        <h2>{t('about.projectTitle')}</h2>
        <p>{t('about.projectText')}</p>
      </section>
      <section>
        <h2>{t('about.responsibleTitle')}</h2>
        <p>{t('about.responsibleText')}</p>
      </section>
      <section>
        <h2>{t('about.sourceTitle')}</h2>
        <p>
          {t('about.sourceText')}{' '}
          <a
            href="https://www.thecocktaildb.com/"
            target="_blank"
            rel="noopener noreferrer"
            className="link"
          >
            TheCocktailDB
          </a>
          . {t('about.sourceNote')}
        </p>
      </section>
      <section id="privacy">
        <h2>{t('about.privacyTitle')}</h2>
        <p>{t('about.privacyText')}</p>
        <p>{t('about.privacyStats')}</p>
        <p>{t('about.privacyStorage')}</p>
      </section>
    </article>
  )
}
