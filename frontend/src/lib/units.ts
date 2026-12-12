// Пересчёт порций и единиц. Чистые функции: всё, что показывает количество в рецепте.

export type UnitSystem = 'ml' | 'oz'

/** Барный стандарт, как и в импорте: 1 oz = 30 мл. */
export const ML_PER_OZ = 30

export const MIN_SERVINGS = 1
export const MAX_SERVINGS = 20

export function clampServings(value: number): number {
  if (!Number.isFinite(value)) return MIN_SERVINGS
  return Math.min(MAX_SERVINGS, Math.max(MIN_SERVINGS, Math.round(value)))
}

const FRACTION_GLYPHS: Record<number, string> = { 1: '¼', 2: '½', 3: '¾' }

/**
 * Число до ближайшей четверти с дробью-символом: 1.5 → «1½», 0.25 → «¼», 2 → «2».
 * От 10 и выше — целое: «10¼ долек» не нужно никому.
 */
export function formatQuarter(value: number, locale: string): string {
  if (value >= 10) return formatDecimal(Math.round(value), locale, 0)
  const quarters = Math.round(value * 4)
  if (quarters === 0) return formatDecimal(value, locale, 2) // очень малое: «0,1»
  const whole = Math.floor(quarters / 4)
  const glyph = FRACTION_GLYPHS[quarters % 4] ?? ''
  if (whole === 0) return glyph
  return `${formatDecimal(whole, locale, 0)}${glyph}`
}

export function formatDecimal(value: number, locale: string, maxFractionDigits = 1): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: maxFractionDigits }).format(value)
}

/** Миллилитры: до 10 мл — с точностью 0,5; дальше — целые. */
export function roundMl(value: number): number {
  return value < 10 ? Math.round(value * 2) / 2 : Math.round(value)
}

export interface DisplayAmount {
  /** Готовая строка числа или null («долить», «по вкусу»). */
  value: string | null
  /** Ключ единицы для перевода (units.<unit>) или null. */
  unit: string | null
  /** Число для выбора формы слова («1 долька» / «2 дольки»). */
  count: number
}

/**
 * Что показать в строке рецепта для amount/unit из API с учётом порций и выбранной
 * системы мер. Не меняет то, что пересчитать нельзя (нет количества, «долить»).
 */
export function displayAmount(
  amount: number | null,
  unit: string | null,
  servings: number,
  system: UnitSystem,
  locale: string,
): DisplayAmount {
  if (unit === 'top') return { value: null, unit: 'top', count: 1 }
  if (amount === null || unit === null) return { value: null, unit: null, count: 0 }
  const scaled = amount * servings
  if (unit === 'ml') {
    if (system === 'oz') {
      const oz = scaled / ML_PER_OZ
      return { value: formatQuarter(oz, locale), unit: 'oz', count: oz }
    }
    const ml = roundMl(scaled)
    return { value: formatDecimal(ml, locale), unit: 'ml', count: ml }
  }
  if (unit === 'g') {
    const grams = scaled < 1 ? Math.round(scaled * 10) / 10 : Math.round(scaled)
    return { value: formatDecimal(grams, locale), unit: 'g', count: grams }
  }
  return { value: formatQuarter(scaled, locale), unit, count: scaled }
}
