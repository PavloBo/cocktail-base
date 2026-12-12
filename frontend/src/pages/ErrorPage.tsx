import { useTranslation } from 'react-i18next'

/** Непредвиденная ошибка рендера: без шапки, чтобы не упасть повторно. */
export function ErrorPage() {
  const { t } = useTranslation()
  return (
    <main className="mx-auto max-w-md px-4 py-24 text-center">
      <h1 className="text-2xl font-semibold">{t('error.title')}</h1>
      <p className="mt-2 text-muted">{t('error.text')}</p>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="btn btn-primary mt-6"
      >
        {t('error.reload')}
      </button>
    </main>
  )
}
