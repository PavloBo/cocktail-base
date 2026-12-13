import { act, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { STORAGE_KEYS } from '../lib/storage'
import { MAX_BAR_SIZE, parseBar, resetBarMemory, useGuestBar } from './barStore'

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
  resetBarMemory()
})

describe('parseBar', () => {
  it.each([
    [null, []],
    ['', []],
    ['not json', []],
    ['{"a":1}', []],
    ['["lime","lime","Bad Slug",5,"mint"]', ['lime', 'mint']],
  ])('%s', (raw, expected) => expect(parseBar(raw)).toEqual(expected))

  it('не больше MAX_BAR_SIZE', () => {
    const many = JSON.stringify(Array.from({ length: 150 }, (_, i) => `i${i}`))
    expect(parseBar(many)).toHaveLength(MAX_BAR_SIZE)
  })
})

describe('useGuestBar', () => {
  it('добавляет, убирает, сохраняет в localStorage', () => {
    const { result } = renderHook(() => useGuestBar())
    act(() => result.current.add('lime'))
    act(() => result.current.toggle('mint'))
    expect(result.current.slugs).toEqual(['lime', 'mint'])
    expect(JSON.parse(localStorage.getItem(STORAGE_KEYS.bar)!)).toEqual(['lime', 'mint'])
    act(() => result.current.toggle('lime'))
    expect(result.current.has('lime')).toBe(false)
    act(() => result.current.clear())
    expect(localStorage.getItem(STORAGE_KEYS.bar)).toBeNull()
    act(() => result.current.restore(['rum']))
    expect(result.current.slugs).toEqual(['rum'])
  })

  it('два хука видят одно и то же', () => {
    const first = renderHook(() => useGuestBar())
    const second = renderHook(() => useGuestBar())
    act(() => first.result.current.add('lime'))
    expect(second.result.current.slugs).toEqual(['lime'])
  })

  it('подхватывает изменения из другой вкладки', () => {
    const { result } = renderHook(() => useGuestBar())
    act(() => {
      localStorage.setItem(STORAGE_KEYS.bar, '["gin"]')
      window.dispatchEvent(new StorageEvent('storage', { key: STORAGE_KEYS.bar }))
    })
    expect(result.current.slugs).toEqual(['gin'])
  })

  it('полный бар не растёт', () => {
    localStorage.setItem(
      STORAGE_KEYS.bar,
      JSON.stringify(Array.from({ length: MAX_BAR_SIZE }, (_, i) => `i${i}`)),
    )
    const { result } = renderHook(() => useGuestBar())
    expect(result.current.isFull).toBe(true)
    act(() => result.current.add('one-more'))
    expect(result.current.slugs).toHaveLength(MAX_BAR_SIZE)
  })

  it('localStorage не принимает запись — бар живёт в памяти', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('quota', 'QuotaExceededError')
    })
    const { result } = renderHook(() => useGuestBar())
    act(() => result.current.add('lime'))
    act(() => result.current.add('mint'))
    expect(result.current.slugs).toEqual(['lime', 'mint'])
    expect(localStorage.getItem(STORAGE_KEYS.bar)).toBeNull()
  })

  it('переполненное хранилище со старым баром — изменения не теряются', () => {
    localStorage.setItem(STORAGE_KEYS.bar, '["rum"]')
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('quota', 'QuotaExceededError')
    })
    const { result } = renderHook(() => useGuestBar())
    act(() => result.current.add('lime'))
    expect(result.current.slugs).toEqual(['rum', 'lime'])
  })
})
