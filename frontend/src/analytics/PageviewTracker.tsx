import { useEffect, useRef } from 'react'
import { useLocation } from 'react-router'
import { useSession } from '../auth/session'
import { pauseTracking, track } from './track'

const UTM = ['utm_source', 'utm_medium', 'utm_campaign'] as const

/**
 * Просмотр страницы на каждую смену пути (query — не новая страница: фильтры
 * каталога пишутся отдельным событием). Реферер и UTM — только у первого
 * просмотра: дальше переходы внутри сайта. Админка не считается, а пока вошёл
 * администратор, не считается ничего — поэтому первый просмотр ждёт ответа о сессии.
 */
export function PageviewTracker() {
  const { pathname, search } = useLocation()
  const first = useRef(true)
  // Тот же путь дважды подряд не считается (в т. ч. двойной запуск эффектов в StrictMode).
  const last = useRef<string | null>(null)
  const session = useSession()
  const ready = !session.isPending
  const admin = session.data?.user?.role === 'admin'

  useEffect(() => {
    pauseTracking(admin)
    return () => pauseTracking(false)
  }, [admin])

  useEffect(() => {
    if (!ready || last.current === pathname) return
    last.current = pathname
    if (/^\/[a-z]{2}\/admin(\/|$)/.test(pathname)) return
    const event: Parameters<typeof track>[0] = { type: 'pageview', path: pathname }
    if (first.current) {
      first.current = false
      if (document.referrer) event.referrer = document.referrer.slice(0, 500)
      const params = new URLSearchParams(search)
      for (const key of UTM) {
        const value = params.get(key)
        if (value) event[key] = value.slice(0, 100)
      }
    }
    track(event)
    // search намеренно не в зависимостях: UTM читается только у первого просмотра.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pathname, ready])

  return null
}
