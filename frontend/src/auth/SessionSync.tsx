import { useEffect, useRef } from 'react'
import { useAgeGate } from '../age-gate/context'
import { forgetGuestBar, readBarSnapshot } from '../bar/barStore'
import { STORAGE_KEYS, writeStorage } from '../lib/storage'
import { useTheme } from '../theme/context'
import { useAuthActions, useSessionLost, useUser } from './session'

/**
 * Что делать, когда пользователь вошёл (любым способом, в том числе через Google
 * и при открытии сайта с живой сессией) — один раз на пользователя за загрузку:
 * - гостевой бар добавляется к серверному (SPEC §4.9) и очищается: дальше бар
 *   вошедшего — серверный, а удалённое из него не вернётся при следующем входе;
 * - подтверждение 18+ переносится в аккаунт и обратно (SPEC §10);
 * - тема: выбранная в профиле важнее, «как в системе» в профиле — берётся из браузера;
 * - единицы: всегда из профиля (у них нет значения «не выбрано»).
 * Дальше смена темы в шапке сохраняется и в профиль.
 */
// Перенос не прошёл (сеть) — повторяем в этой же загрузке: иначе гостевой бар
// перенёсся бы при следующей и вернул то, что успели убрать из серверного.
const MERGE_RETRY_DELAYS = [2_000, 10_000, 30_000]

function mergeGuestBar(merge: (slugs: readonly string[]) => Promise<void>, attempt = 0) {
  const bar = readBarSnapshot()
  if (!bar.length) return
  merge(bar)
    .then(forgetGuestBar)
    .catch(() => {
      const delay = MERGE_RETRY_DELAYS[attempt]
      if (delay !== undefined) setTimeout(() => mergeGuestBar(merge, attempt + 1), delay)
    })
}

export function SessionSync() {
  useSessionLost()
  const user = useUser()
  const actions = useAuthActions()
  const ageGate = useAgeGate()
  const theme = useTheme()
  const syncedFor = useRef<number | null>(null)

  useEffect(() => {
    if (!user) {
      // Вышли (или сессия потеряна): 18+ из аккаунта на устройстве не остаётся.
      if (syncedFor.current !== null) ageGate.forgetAccount()
      syncedFor.current = null
      return
    }
    if (syncedFor.current === user.id) return
    syncedFor.current = user.id

    mergeGuestBar(actions.mergeBar)

    if (user.age_confirmed) {
      ageGate.confirmFromAccount()
    } else if (ageGate.status === 'confirmed') {
      // Гость подтвердил 18+ на этом устройстве после последнего выхода — в аккаунт.
      void actions
        .confirmAge()
        .then(() => ageGate.confirmFromAccount())
        .catch(() => undefined)
    }

    const changes: Parameters<typeof actions.updateProfile>[0] = {}
    if (user.theme !== 'auto') theme.setPreference(user.theme)
    else if (theme.preference !== 'auto') changes.theme = theme.preference
    writeStorage(STORAGE_KEYS.units, user.units === 'ml' ? null : user.units)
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
