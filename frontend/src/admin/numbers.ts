/** Число из поля: null — пусто, undefined — не число (ошибка, а не тихий null). */
export function parseNumber(value: string): number | null | undefined {
  const trimmed = value.trim().replace(',', '.')
  if (!trimmed) return null
  const number = Number(trimmed)
  return Number.isFinite(number) ? number : undefined
}
