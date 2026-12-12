import { useTranslation } from 'react-i18next'
import { useTheme } from '../theme/context'
import { nextThemePreference, type ThemePreference } from '../theme/theme'

const ICONS: Record<ThemePreference, React.ReactNode> = {
  auto: (
    <>
      <circle cx="10" cy="10" r="6.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
      <path d="M10 3.5a6.5 6.5 0 0 1 0 13z" fill="currentColor" />
    </>
  ),
  light: (
    <>
      <circle cx="10" cy="10" r="3.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
      <path
        d="M10 2v2M10 16v2M2 10h2M16 10h2M4.3 4.3l1.4 1.4M14.3 14.3l1.4 1.4M4.3 15.7l1.4-1.4M14.3 5.7l1.4-1.4"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </>
  ),
  dark: (
    <path
      d="M15.5 12.5A6.5 6.5 0 0 1 7.5 4.5a6.5 6.5 0 1 0 8 8z"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinejoin="round"
    />
  ),
}

/** Переключает тему по кругу: как в системе → светлая → тёмная. */
export function ThemeSwitcher() {
  const { t } = useTranslation()
  const { preference, setPreference } = useTheme()
  const label = t('theme.label', { name: t(`theme.${preference}`) })

  return (
    <button
      type="button"
      onClick={() => setPreference(nextThemePreference(preference))}
      aria-label={label}
      title={label}
      className="rounded-full border border-border p-1.5 text-muted hover:text-text"
    >
      <svg viewBox="0 0 20 20" className="size-5" aria-hidden="true">
        {ICONS[preference]}
      </svg>
    </button>
  )
}
