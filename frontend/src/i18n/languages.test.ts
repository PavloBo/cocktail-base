import { describe, expect, it } from 'vitest'
import en from '../locales/en/common.json'
import ru from '../locales/ru/common.json'
import uk from '../locales/uk/common.json'
import { languageFromPath, switchLanguagePath } from './languages'

function keys(value: object, prefix = ''): string[] {
  return Object.entries(value).flatMap(([key, child]) =>
    typeof child === 'object' && child ? keys(child, `${prefix}${key}.`) : [`${prefix}${key}`],
  )
}

const withoutPlurals = (list: string[]) =>
  new Set(list.map((key) => key.replace(/_(one|few|many|other)$/, '')))

describe('языки', () => {
  it('язык из пути', () => {
    expect(languageFromPath('/uk/cocktails')).toBe('uk')
    expect(languageFromPath('/')).toBeNull()
    expect(languageFromPath('/de/x')).toBeNull()
  })

  it('смена языка сохраняет путь и query', () => {
    expect(switchLanguagePath('/ru/about', '?x=1', 'en')).toBe('/en/about?x=1')
    expect(switchLanguagePath('/ru', '', 'uk')).toBe('/uk')
    expect(switchLanguagePath('/de/about', '', 'en')).toBe('/en/de/about')
  })

  it('у каждого языка есть все формы множественного числа', () => {
    for (const [language, dictionary] of Object.entries({ ru, uk, en })) {
      const categories = new Intl.PluralRules(language).resolvedOptions().pluralCategories
      const plural = keys(dictionary).filter((key) => /_(one|few|many|other)$/.test(key))
      const bases = new Set(plural.map((key) => key.replace(/_[a-z]+$/, '')))
      for (const base of bases) {
        for (const category of categories) expect(plural).toContain(`${base}_${category}`)
      }
    }
  })

  it('во всех словарях одинаковые ключи', () => {
    const base = withoutPlurals(keys(ru))
    expect(withoutPlurals(keys(uk))).toEqual(base)
    expect(withoutPlurals(keys(en))).toEqual(base)
  })
})
