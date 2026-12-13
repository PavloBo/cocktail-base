import { readStorage, STORAGE_KEYS, writeStorage } from '../lib/storage'

/** unknown — ещё не спрашивали; declined — ответили «Нет». */
export type AgeGateStatus = 'unknown' | 'confirmed' | 'declined'

// В хранилище 'account' — подтверждение пришло из аккаунта (или ушло в него). При
// выходе оно забывается: на общем компьютере следующий не получит чужое «18+» ни
// как гость, ни в свой аккаунт. 'confirmed' — ответ гостя после последнего выхода.
const FROM_ACCOUNT = 'account'

export function readAgeGateStatus(): AgeGateStatus {
  const stored = readStorage(STORAGE_KEYS.ageGate)
  if (stored === FROM_ACCOUNT) return 'confirmed'
  return stored === 'confirmed' || stored === 'declined' ? stored : 'unknown'
}

export function saveAgeGateStatus(status: AgeGateStatus, { fromAccount = false } = {}): void {
  const stored = status === 'confirmed' && fromAccount ? FROM_ACCOUNT : status
  writeStorage(STORAGE_KEYS.ageGate, stored === 'unknown' ? null : stored)
}

/** Подтверждение из аккаунта забыть (выход). Возвращает новый статус. */
export function forgetAccountAgeConfirmation(): AgeGateStatus {
  if (readStorage(STORAGE_KEYS.ageGate) === FROM_ACCOUNT) writeStorage(STORAGE_KEYS.ageGate, null)
  return readAgeGateStatus()
}

/** Нужно ли закрыть этот контент гейтом. Безалкогольное доступно всем. */
export function needsAgeGate(isAlcoholic: boolean, status: AgeGateStatus): boolean {
  return isAlcoholic && status !== 'confirmed'
}
