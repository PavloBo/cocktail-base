import { useCallback, useState } from 'react'
import { useAuthActions, useUser } from '../auth/session'
import { readStorage, STORAGE_KEYS, writeStorage } from './storage'
import type { UnitSystem } from './units'

/** Мл или унции — выбор запоминается в браузере, а у вошедшего — и в профиле. */
export function useUnitSystem(): [UnitSystem, (system: UnitSystem) => void] {
  const user = useUser()
  const actions = useAuthActions()
  const [system, setSystem] = useState<UnitSystem>(() =>
    readStorage(STORAGE_KEYS.units) === 'oz' ? 'oz' : 'ml',
  )
  const update = useCallback(
    (next: UnitSystem) => {
      writeStorage(STORAGE_KEYS.units, next === 'ml' ? null : next)
      setSystem(next)
      if (user && user.units !== next) void actions.updateProfile({ units: next }).catch(() => {})
    },
    [user, actions],
  )
  return [system, update]
}
