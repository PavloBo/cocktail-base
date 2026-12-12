/** Номера страниц вокруг текущей: 1 … 4 5 [6] 7 8 … 20. */
export function pageWindow(page: number, pageCount: number): (number | 'gap')[] {
  const pages = new Set([1, pageCount, page - 2, page - 1, page, page + 1, page + 2])
  const sorted = [...pages].filter((p) => p >= 1 && p <= pageCount).sort((a, b) => a - b)
  const result: (number | 'gap')[] = []
  for (const p of sorted) {
    const previous = result[result.length - 1]
    if (typeof previous === 'number' && p - previous > 1) result.push('gap')
    result.push(p)
  }
  return result
}

/** Есть результаты, но на запрошенной странице пусто. */
export function isOutOfRange(data: { total: number; items: unknown[] }, page: number): boolean {
  return page > 1 && data.items.length === 0 && data.total > 0
}
