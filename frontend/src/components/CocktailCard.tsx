import { Link } from 'react-router'
import type { CocktailBrief, CocktailSummary } from '../api/types'
import { localePath, useLanguage } from '../i18n/useLanguage'
import { cocktailImage } from '../lib/images'
import { AlcoholBadge, FallbackMark } from './Badges'
import { Picture } from './Picture'

function isSummary(cocktail: CocktailBrief): cocktail is CocktailSummary {
  return 'tags' in cocktail
}

export function CocktailCard({ cocktail }: { cocktail: CocktailBrief | CocktailSummary }) {
  const language = useLanguage()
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
        <h3 className="font-medium leading-snug">
          {/* Ссылка растянута на всю карточку (after:absolute), фокус — на названии. */}
          <Link
            to={localePath(language, `/cocktails/${cocktail.slug}`)}
            className="after:absolute after:inset-0 group-hover:text-accent"
          >
            {cocktail.name}
          </Link>
          <FallbackMark show={cocktail.is_fallback} />
        </h3>
        {meta && <p className="mt-0.5 text-sm text-muted">{meta}</p>}
      </div>
    </article>
  )
}

export function CocktailGrid({ cocktails }: { cocktails: (CocktailBrief | CocktailSummary)[] }) {
  return (
    <ul className="grid grid-cols-1 gap-4 min-[420px]:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
      {cocktails.map((cocktail) => (
        <li key={cocktail.slug}>
          <CocktailCard cocktail={cocktail} />
        </li>
      ))}
    </ul>
  )
}
