import { useEffect, useState } from 'react'

type ApiStatus = 'loading' | 'ok' | 'error'

function App() {
  const [status, setStatus] = useState<ApiStatus>('loading')

  useEffect(() => {
    fetch('/api/v1/health')
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(String(res.status)))))
      .then((data: { status: string }) => setStatus(data.status === 'ok' ? 'ok' : 'error'))
      .catch(() => setStatus('error'))
  }, [])

  const label = {
    loading: 'проверка…',
    ok: 'доступен',
    error: 'недоступен',
  }[status]

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center gap-4 p-6">
      <h1 className="text-4xl font-semibold">Drink</h1>
      <p className="text-muted">База коктейлей — каркас проекта.</p>
      <p className="rounded-lg border border-border bg-surface p-4">
        API: <span data-testid="api-status">{label}</span>
      </p>
    </main>
  )
}

export default App
