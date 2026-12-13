import { useEffect } from 'react'
import { useBlocker } from 'react-router'

/**
 * Несохранённая форма админки: переход по ссылке спрашивает «уйти?», закрытие
 * вкладки — браузер спросит сам. Длинный трёхъязычный коктейль не теряется от
 * случайного клика по меню.
 */
export function useUnsavedGuard(dirty: boolean) {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname,
  )
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  return blocker
}
