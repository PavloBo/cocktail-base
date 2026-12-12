import { useEffect, useRef } from 'react'
import { useAgeGate } from '../age-gate/context'
import { readBarSnapshot } from '../bar/barStore'
import { readStorage, STORAGE_KEYS, writeStorage } from '../lib/storage'
import { useTheme } from '../theme/context'
import { useAuthActions, useUser } from './session'

/**
 * Что делать, когда пользователь вошёл (любым способом, в том числе через Google
 * и при открытии сайта с живой сессией) — один раз на пользователя за загрузку:
 * - гостевой бар добавляется к серверному (SPEC §4.9; показ серверного бара — этап 8);
 * - подтверждение 18+ переносится в аккаунт и обратно (SPEC §10);
 * - тема и единицы: выбранное в профиле важнее; не выбранное там берётся из браузера.
 * Дальше смена темы в шапке сохраняется и в профиль.
 */
export function SessionSync() {
  const user = useUser()
  const actions = useAuthActions()
  const ageGate = useAgeGate()
  const theme = useTheme()
  const syncedFor = useRef<number | null>(null)

  useEffect(() => {
    if (!user) {
      syncedFor.current = null
      return
    }
    if (syncedFor.current === user.id) return
    syncedFor.current = user.id

    const bar = readBarSnapshot()
    if (bar.length) void actions.mergeBar(bar).catch(() => undefined)

    if (ageGate.status === 'confirmed' && !user.age_confirmed) {
      void actions.confirmAge().catch(() => undefined)
    } else if (user.age_confirmed && ageGate.status !== 'confirmed') {
      ageGate.confirm()
    }

    const changes: Parameters<typeof actions.updateProfile>[0] = {}
    if (user.theme !== 'auto') theme.setPreference(user.theme)
    else if (theme.preference !== 'auto') changes.theme = theme.preference
    const localUnits = readStorage(STORAGE_KEYS.units) === 'oz' ? 'oz' : 'ml'
    if (user.units !== 'ml') writeStorage(STORAGE_KEYS.units, user.units)
    else if (localUnits !== 'ml') changes.units = localUnits
    if (Object.keys(changes).length) void actions.updateProfile(changes).catch(() => undefined)
    // Синхронизация — по смене пользователя, не по каждому изменению профиля.
  }, [user, actions, ageGate, theme])

  // Тему сменили в шапке — сохраняем в профиль. Реагируем только на смену темы,
  // а не на появление пользователя: первичную сверку делает эффект выше.
  const lastTheme = useRef(theme.preference)
  useEffect(() => {
    if (lastTheme.current === theme.preference) return
    lastTheme.current = theme.preference
    if (!user || syncedFor.current !== user.id || theme.preference === user.theme) return
    void actions.updateProfile({ theme: theme.preference }).catch(() => undefined)
  }, [theme.preference, user, actions])

  return null
}
