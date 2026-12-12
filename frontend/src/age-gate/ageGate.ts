import { readStorage, STORAGE_KEYS, writeStorage } from '../lib/storage'

/** unknown — ещё не спрашивали; declined — ответили «Нет». */
export type AgeGateStatus = 'unknown' | 'confirmed' | 'declined'

export function readAgeGateStatus(): AgeGateStatus {
  const stored = readStorage(STORAGE_KEYS.ageGate)
  return stored === 'confirmed' || stored === 'declined' ? stored : 'unknown'
}

export function saveAgeGateStatus(status: AgeGateStatus): void {
  writeStorage(STORAGE_KEYS.ageGate, status === 'unknown' ? null : status)
}

/** Нужно ли закрыть этот контент гейтом. Безалкогольное доступно всем. */
export function needsAgeGate(isAlcoholic: boolean, status: AgeGateStatus): boolean {
  return isAlcoholic && status !== 'confirmed'
}
