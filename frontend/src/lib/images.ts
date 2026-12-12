const COCKTAILDB = 'https://www.thecocktaildb.com/'

/**
 * Превью картинок TheCocktailDB: у фото коктейлей есть /small (~100px) и /medium
 * (~350px), у ингредиентов — -Small.png и -Medium.png. Чужие адреса не трогаем.
 */
export function cocktailImage(url: string | null, size: 'medium' | 'full'): string | null {
  if (!url) return null
  if (size === 'medium' && url.startsWith(`${COCKTAILDB}images/media/drink/`))
    return `${url}/medium`
  return url
}

export function ingredientImage(url: string | null, size: 'small' | 'medium'): string | null {
  if (!url) return null
  if (size === 'small' && url.startsWith(COCKTAILDB))
    return url.replace(/-Medium\.png$/, '-Small.png')
  return url
}
