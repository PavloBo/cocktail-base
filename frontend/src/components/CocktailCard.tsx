import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { CocktailBrief, CocktailSummary } from '../api/types'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { cocktailImage } from '../lib/images'
import { AlcoholBadge, FallbackMark } from './Badges'
import { Picture } from './Picture'

function isSummary(cocktail: CocktailBrief): cocktail is CocktailSummary {
  return 'tags' in cocktail
}

interface CardProps {
  cocktail: CocktailBrief | CocktailSummary
  /** Уровень заголовка карточки — следующий после заголовка раздела. */
  headingLevel?: 2 | 3
  /** Дополнительный блок под названием (подбор: чего не хватает). Кнопки в нём
   * поднимаются над растянутой ссылкой карточки. */
  children?: ReactNode
}

export function CocktailCard({ cocktail, headingLevel = 3, children }: CardProps) {
  const language = useLanguage()
  const Heading = headingLevel === 2 ? 'h2' : 'h3'
  const meta = isSummary(cocktail)
    ? [cocktail.glass?.name, cocktail.abv_estimate ? `${Math.round(cocktail.abv_estimate)}%` : null]
        .filter(Boolean)
        .join(' · ')
    : ''

  return (
    <article className="group relative overflow-hidden rounded-2xl border border-border bg-surface shadow-sm transition hover:shadow-md">
      <Picture
        src={cocktailImage(cocktail.image_url, 'medium')}
        alt=""
        className="aspect-square w-full"
      />
      {cocktail.is_alcoholic && (
        <div className="absolute top-2 right-2">
          <AlcoholBadge />
        </div>
      )}
      <div className="p-3">
        <Heading className="font-medium leading-snug">
          {/* Ссылка растянута на всю карточку (after:absolute), фокус — на названии. */}
          <Link
            to={localePath(language, `/cocktails/${cocktail.slug}`)}
            className="after:absolute after:inset-0 group-hover:text-accent"
          >
            {cocktail.name}
          </Link>
          <FallbackMark show={cocktail.is_fallback} />
        </Heading>
        {meta && <p className="mt-0.5 text-sm text-muted">{meta}</p>}
        {children && <div className="relative z-10 mt-2">{children}</div>}
      </div>
    </article>
  )
}

export function CocktailGrid({
  cocktails,
  headingLevel,
}: {
  cocktails: (CocktailBrief | CocktailSummary)[]
  headingLevel?: 2 | 3
}) {
  return (
    <ul className="grid grid-cols-1 gap-4 min-[420px]:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
      {cocktails.map((cocktail) => (
        <li key={cocktail.slug}>
          <CocktailCard cocktail={cocktail} headingLevel={headingLevel} />
        </li>
      ))}
    </ul>
  )
}
