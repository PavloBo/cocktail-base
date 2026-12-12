import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'

describe('App', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('показывает, что API доступен', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({ ok: true, json: () => Promise.resolve({ status: 'ok' }) }),
    )
    render(<App />)
    expect(screen.getByRole('heading', { name: 'Drink' })).toBeInTheDocument()
    expect(await screen.findByText('доступен')).toBeInTheDocument()
  })

  it('показывает ошибку, если API не отвечает', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    render(<App />)
    expect(await screen.findByText('недоступен')).toBeInTheDocument()
  })
})
