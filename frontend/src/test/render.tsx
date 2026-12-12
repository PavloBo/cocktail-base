import { QueryClient } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'
import { AppProviders } from '../app/AppProviders'
import { routes } from '../app/routes'

export function renderApp(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const result = render(
    <AppProviders queryClient={queryClient}>
      <RouterProvider router={router} />
    </AppProviders>,
  )
  return { ...result, router }
}

/** Подменяет fetch: отвечает total в зависимости от include_alcoholic. */
export function mockCatalogApi({ total = 444, nonAlcoholic = 44 } = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), 'http://localhost')
    const alcoholic = url.searchParams.get('include_alcoholic') === 'true'
    return new Response(
      JSON.stringify({ items: [], total: alcoholic ? total : nonAlcoholic, page: 1, page_size: 1 }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    )
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}
