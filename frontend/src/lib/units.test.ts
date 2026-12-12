import { describe, expect, it } from 'vitest'
import { clampServings, displayAmount, formatQuarter, roundMl } from './units'

describe('formatQuarter', () => {
  it.each([
    [0.25, '¼'],
    [0.5, '½'],
    [0.75, '¾'],
    [1, '1'],
    [1.5, '1½'],
    [2.3, '2⅓'],
    [2.45, '2½'],
    [0.3, '⅓'],
    [0.66, '⅔'],
    [0.2, '¼'],
    [0.95, '1'],
    [9.9, '10'],
    [12.4, '12'],
    [0.1, '0,1'],
  ])('%s → %s', (value, expected) => {
    expect(formatQuarter(value, 'ru')).toBe(expected)
  })
})

describe('roundMl', () => {
  it.each([
    [7.3, 7.5],
    [22.5, 23],
    [44.6, 45],
    [0.2, 0],
  ])('%s → %s', (value, expected) => expect(roundMl(value)).toBe(expected))
})

describe('displayAmount', () => {
  it('мл без пересчёта', () => {
    expect(displayAmount(45, 'ml', 1, 'ml', 'ru')).toEqual({ value: '45', unit: 'ml', count: 45 })
  })

  it('порции умножают количество', () => {
    expect(displayAmount(22.5, 'ml', 3, 'ml', 'ru').value).toBe('68')
    expect(displayAmount(0.5, 'piece', 3, 'ml', 'ru').value).toBe('1½')
  })

  it('мл → oz четвертями', () => {
    expect(displayAmount(45, 'ml', 1, 'oz', 'ru')).toEqual({ value: '1½', unit: 'oz', count: 1.5 })
    expect(displayAmount(22.5, 'ml', 1, 'oz', 'en').value).toBe('¾')
    expect(displayAmount(60, 'ml', 2, 'oz', 'en').value).toBe('4')
  })

  it('oz не трогает нечисловые и не-объёмные единицы', () => {
    expect(displayAmount(2, 'dash', 1, 'oz', 'ru')).toEqual({ value: '2', unit: 'dash', count: 2 })
    expect(displayAmount(1, 'tsp', 2, 'oz', 'ru').value).toBe('2')
  })

  it('граммы — целые, а меньше грамма — с десятыми', () => {
    expect(displayAmount(12.6, 'g', 1, 'ml', 'ru').value).toBe('13')
    expect(displayAmount(0.25, 'g', 1, 'ml', 'ru').value).toBe('0,3')
  })

  it('«долить» и «по вкусу» не пересчитываются', () => {
    expect(displayAmount(null, 'top', 4, 'oz', 'ru')).toEqual({
      value: null,
      unit: 'top',
      count: 1,
    })
    expect(displayAmount(null, null, 4, 'ml', 'ru')).toEqual({ value: null, unit: null, count: 0 })
    expect(displayAmount(2, null, 4, 'ml', 'ru').value).toBeNull()
  })

  it('десятичный разделитель по языку', () => {
    expect(displayAmount(7.5, 'ml', 1, 'ml', 'ru').value).toBe('7,5')
    expect(displayAmount(7.5, 'ml', 1, 'ml', 'en').value).toBe('7.5')
  })
})

describe('clampServings', () => {
  it.each([
    [0, 1],
    [3.6, 4],
    [99, 20],
    [Number.NaN, 1],
  ])('%s → %s', (value, expected) => expect(clampServings(value)).toBe(expected))
})

describe('форма слова — по показанному числу', () => {
  it.each([
    // 0,3 части × 3 = 0,9 → на экране «1», значит и «часть», а не «части».
    [0.3, 'part', 3, 'ml', { value: '1', count: 1 }],
    [10.4, 'wedge', 1, 'ml', { value: '10', count: 10 }],
    [0.99, 'slice', 1, 'ml', { value: '1', count: 1 }],
    [29, 'ml', 1, 'oz', { value: '1', count: 1 }],
    [0.3, 'tsp', 1, 'ml', { value: '⅓', count: 1 / 3 }],
  ] as const)('%s %s × %s', (amount, unit, servings, system, expected) => {
    expect(displayAmount(amount, unit, servings, system, 'ru')).toMatchObject(expected)
  })
})
