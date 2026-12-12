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

// Дробные части, которые умеем показывать символом. Трети нужны для шотов и сиропов:
// 0,3 части — это ⅓, а не ¼ (ошибка в 25 %).
const FRACTIONS: [number, string][] = [
  [0, ''],
  [1 / 4, '¼'],
  [1 / 3, '⅓'],
  [1 / 2, '½'],
  [2 / 3, '⅔'],
  [3 / 4, '¾'],
  [1, ''],
]

export interface Rounded {
  /** Строка для показа: «1½», «⅓», «12», «0,1». */
  text: string
  /** Число, которое эта строка означает, — по нему выбирается форма слова. */
  value: number
}

/**
 * Число до ближайшей «кухонной» дроби (¼ ⅓ ½ ⅔ ¾): 1.5 → «1½», 0.3 → «⅓», 2 → «2».
 * От 10 и выше — целое: «10¼ долек» не нужно никому.
 */
export function roundFraction(value: number, locale: string): Rounded {
  if (value >= 10) {
    const whole = Math.round(value)
    return { text: formatDecimal(whole, locale, 0), value: whole }
  }
  let whole = Math.floor(value)
  const [fraction, glyph] = FRACTIONS.reduce((best, candidate) =>
    Math.abs(value - whole - candidate[0]) < Math.abs(value - whole - best[0]) ? candidate : best,
  )
  if (fraction === 1) whole += 1
  if (whole === 0 && fraction === 0) {
    // Очень малое (меньше ⅛): «0,1», а не «0».
    const tiny = Number(value.toFixed(2))
    return { text: formatDecimal(tiny, locale, 2), value: tiny }
  }
  const shown = whole + (fraction === 1 ? 0 : fraction)
  return { text: whole === 0 ? glyph : `${formatDecimal(whole, locale, 0)}${glyph}`, value: shown }
}

export function formatQuarter(value: number, locale: string): string {
  return roundFraction(value, locale).text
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
      const oz = roundFraction(scaled / ML_PER_OZ, locale)
      return { value: oz.text, unit: 'oz', count: oz.value }
    }
    const ml = roundMl(scaled)
    return { value: formatDecimal(ml, locale), unit: 'ml', count: ml }
  }
  if (unit === 'g') {
    const grams = scaled < 1 ? Math.round(scaled * 10) / 10 : Math.round(scaled)
    return { value: formatDecimal(grams, locale), unit: 'g', count: grams }
  }
  const rounded = roundFraction(scaled, locale)
  return { value: rounded.text, unit, count: rounded.value }
}
