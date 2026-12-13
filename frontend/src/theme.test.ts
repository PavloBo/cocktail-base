/// <reference types="node" />
import { describe, expect, it } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

// CSS-модули Vitest подменяет пустышкой — читаем файл как есть.
const css = readFileSync(resolve(process.cwd(), 'src/index.css'), 'utf-8')

/** Токены темы из блока `selector { --token-…: #rrggbb; }`. */
function tokens(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`)
  expect(start, selector).toBeGreaterThanOrEqual(0)
  const block = css.slice(start, css.indexOf('}', start))
  return Object.fromEntries(
    [...block.matchAll(/--token-([a-z-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1], m[2]]),
  )
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const v = parseInt(hex.slice(i, i + 2), 16) / 255
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrast(a: string, b: string): number {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}

// Светлая — :root, тёмная — [data-theme='dark'] (ей же равна системная тёмная).
const THEMES = { light: tokens(':root'), dark: tokens(":root[data-theme='dark']") }

describe('контраст токенов темы (WCAG AA)', () => {
  it('системная тёмная тема совпадает с выбранной тёмной', () => {
    expect(tokens(":root:not([data-theme='light'])")).toEqual(THEMES.dark)
  })

  for (const [name, t] of Object.entries(THEMES)) {
    it(`${name}: текст ≥ 4.5:1, границы полей ≥ 3:1`, () => {
      for (const background of [t.bg, t.surface]) {
        for (const ink of ['text', 'muted', 'accent', 'success', 'warning']) {
          expect(contrast(t[ink], background), `${ink} на ${background}`).toBeGreaterThanOrEqual(
            4.5,
          )
        }
        expect(contrast(t['input-border'], background)).toBeGreaterThanOrEqual(3)
      }
      expect(contrast(t['on-accent'], t.accent)).toBeGreaterThanOrEqual(4.5)
    })
  }
})
