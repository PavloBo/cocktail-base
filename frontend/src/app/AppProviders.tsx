import { QueryClientProvider, type QueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { AgeGateProvider } from '../age-gate/AgeGateProvider'
import { createQueryClient } from '../api/queryClient'
import { ThemeProvider } from '../theme/ThemeProvider'

export function AppProviders({
  children,
  queryClient,
}: {
  children: ReactNode
  queryClient?: QueryClient
}) {
  const [client] = useState(() => queryClient ?? createQueryClient())
  return (
    <QueryClientProvider client={client}>
      <ThemeProvider>
        <AgeGateProvider>{children}</AgeGateProvider>
      </ThemeProvider>
    </QueryClientProvider>
  )
}
