import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { ThemeContext } from './context'
import { readThemePreference, saveThemePreference, type ThemePreference } from './theme'

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [preference, setState] = useState<ThemePreference>(readThemePreference)

  const setPreference = useCallback((next: ThemePreference) => {
    saveThemePreference(next)
    setState(next)
  }, [])

  const value = useMemo(() => ({ preference, setPreference }), [preference, setPreference])
  return <ThemeContext value={value}>{children}</ThemeContext>
}
