import { createContext, useContext } from 'react'
import type { AgeGateStatus } from './ageGate'

export interface AgeGateContextValue {
  status: AgeGateStatus
  /** Можно ли запрашивать и показывать алкогольное (параметр include_alcoholic API). */
  includeAlcoholic: boolean
  isPromptOpen: boolean
  /** Открыть модалку «Вам есть 18?». */
  requestConfirmation: () => void
  confirm: () => void
  decline: () => void
  /** Закрыть модалку без ответа (Esc, «Закрыть»). */
  dismiss: () => void
  /** 18+ подтверждено в аккаунте вошедшего (забудется при выходе). */
  confirmFromAccount: () => void
  /** Выход: забыть подтверждение, пришедшее из аккаунта. */
  forgetAccount: () => void
}

export const AgeGateContext = createContext<AgeGateContextValue | null>(null)

export function useAgeGate(): AgeGateContextValue {
  const value = useContext(AgeGateContext)
  if (!value) throw new Error('useAgeGate must be used inside AgeGateProvider')
  return value
}
