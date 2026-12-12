import { useCallback, useState } from 'react'
import { readStorage, STORAGE_KEYS, writeStorage } from './storage'
import type { UnitSystem } from './units'

/** Мл или унции — выбор запоминается в браузере (у пользователя — профиль, этап 8). */
export function useUnitSystem(): [UnitSystem, (system: UnitSystem) => void] {
  const [system, setSystem] = useState<UnitSystem>(() =>
    readStorage(STORAGE_KEYS.units) === 'oz' ? 'oz' : 'ml',
  )
  const update = useCallback((next: UnitSystem) => {
    writeStorage(STORAGE_KEYS.units, next === 'ml' ? null : next)
    setSystem(next)
  }, [])
  return [system, update]
}
