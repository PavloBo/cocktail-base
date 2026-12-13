import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { STORAGE_KEYS } from '../lib/storage'
import {
  forgetAccountAgeConfirmation,
  readAgeGateStatus,
  saveAgeGateStatus,
  type AgeGateStatus,
} from './ageGate'
import { AgeGateContext } from './context'
import { AgeGateModal } from './AgeGateModal'

export function AgeGateProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AgeGateStatus>(readAgeGateStatus)
  const [isPromptOpen, setPromptOpen] = useState(false)

  // Ответ в другой вкладке применяется и здесь.
  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === null || event.key === STORAGE_KEYS.ageGate) setStatus(readAgeGateStatus())
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  const answer = useCallback((next: AgeGateStatus) => {
    saveAgeGateStatus(next)
    setStatus(next)
    setPromptOpen(false)
  }, [])

  // Колбэки стабильны: AgeGated открывает модалку в эффекте и не должен
  // открывать её снова после «Закрыть».
  const requestConfirmation = useCallback(() => setPromptOpen(true), [])
  const confirm = useCallback(() => answer('confirmed'), [answer])
  const decline = useCallback(() => answer('declined'), [answer])
  const dismiss = useCallback(() => setPromptOpen(false), [])
  const confirmFromAccount = useCallback(() => {
    saveAgeGateStatus('confirmed', { fromAccount: true })
    setStatus('confirmed')
  }, [])
  const forgetAccount = useCallback(() => setStatus(forgetAccountAgeConfirmation()), [])

  const value = useMemo(
    () => ({
      status,
      includeAlcoholic: status === 'confirmed',
      isPromptOpen,
      requestConfirmation,
      confirm,
      decline,
      dismiss,
      confirmFromAccount,
      forgetAccount,
    }),
    [
      status,
      isPromptOpen,
      requestConfirmation,
      confirm,
      decline,
      dismiss,
      confirmFromAccount,
      forgetAccount,
    ],
  )

  return (
    <AgeGateContext value={value}>
      {children}
      {isPromptOpen && <AgeGateModal onConfirm={confirm} onDecline={decline} onDismiss={dismiss} />}
    </AgeGateContext>
  )
}
