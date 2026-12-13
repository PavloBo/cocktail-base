import { QueryClient } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'
import { BAR_KEY, barSettled, resetBarSync, sendBarWrite, sessionGeneration } from './serverBarSync'

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((done) => {
    resolve = done
  })
  return { promise, resolve }
}

describe('очередь записей серверного бара', () => {
  it('запросы уходят по одному, итог — ответ последнего', async () => {
    const queryClient = new QueryClient()
    const first = deferred<{ ingredients: string[] }>()
    const second = vi.fn(async () => ({ ingredients: ['lime', 'mint'] }))
    sendBarWrite(queryClient, ['lime'], () => first.promise)
    sendBarWrite(queryClient, ['lime', 'mint'], second)
    expect(queryClient.getQueryData(BAR_KEY)).toEqual(['lime', 'mint'])
    expect(second).not.toHaveBeenCalled()
    // Промежуточный ответ не перетирает то, что уже показано.
    first.resolve({ ingredients: ['lime'] })
    await barSettled()
    expect(second).toHaveBeenCalledOnce()
    expect(queryClient.getQueryData(BAR_KEY)).toEqual(['lime', 'mint'])
  })

  it('после выхода запросы прежнего пользователя не уходят и не пишут в кеш', async () => {
    const queryClient = new QueryClient()
    const first = deferred<{ ingredients: string[] }>()
    const second = vi.fn(async () => ({ ingredients: ['lime', 'mint'] }))
    sendBarWrite(queryClient, ['lime'], () => first.promise)
    sendBarWrite(queryClient, ['lime', 'mint'], second)
    resetBarSync()
    queryClient.removeQueries({ queryKey: BAR_KEY })
    first.resolve({ ingredients: ['lime'] })
    await first.promise
    await new Promise((done) => setTimeout(done, 0))
    expect(second).not.toHaveBeenCalled()
    expect(queryClient.getQueryData(BAR_KEY)).toBeUndefined()
  })
})

describe('поколение пользователя', () => {
  it('меняется при сбросе — по нему личные ответы прежнего не попадают в кеш', () => {
    const before = sessionGeneration()
    resetBarSync()
    expect(sessionGeneration()).toBe(before + 1)
  })
})
