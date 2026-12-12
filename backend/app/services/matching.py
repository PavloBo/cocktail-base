"""Подбор «что приготовить из моего бара» (SPEC §4.1).

Правила:
- базовые ингредиенты (`is_basic`: лёд, вода, сахар…) есть всегда;
- опциональные строки рецепта не бывают «недостающими»;
- ингредиент есть, если он в баре или в баре есть его замена (тогда она в `substitutions`);
  базовая замена тоже годится: сахарный сироп → сахар;
- коктейль попадает в выдачу, если в нём есть хотя бы один ингредиент из бара и не
  хватает не больше `max_missing` — иначе пустой бар «подбирал» бы всё подряд;
- порядок: меньше недостающих → больше доля имеющихся → популярнее.

Считается в Python по строкам рецептов: на тысяче коктейлей это несколько тысяч строк
и единицы миллисекунд, а логика (замены, базовые, опциональные) остаётся читаемой.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Cocktail, CocktailIngredient, Ingredient, Substitution
from app.models.visibility import is_public
from app.schemas.catalog import IngredientRef, MatchResult, UsedSubstitution
from app.services.catalog import (
    CocktailFilters,
    cocktail_list_options,
    cocktail_summary,
    filtered_cocktails,
    ingredient_ref,
)


@dataclass
class _Candidate:
    cocktail_id: int
    popularity: int
    matched: int = 0
    required: int = 0
    missing: list[int] = field(default_factory=list)
    # (ингредиент рецепта, замена из бара)
    substitutions: list[tuple[int, int]] = field(default_factory=list)

    @property
    def sort_key(self) -> tuple:
        share = self.matched / self.required if self.required else 0
        return (len(self.missing), -share, -self.popularity, self.cocktail_id)


@dataclass(frozen=True)
class MatchOutcome:
    items: list[MatchResult]
    total: int
    counts: list[int]


def _bar_ids(db: Session, slugs: Sequence[str]) -> set[int]:
    if not slugs:
        return set()
    return set(
        db.scalars(select(Ingredient.id).where(Ingredient.slug.in_(slugs), is_public(Ingredient)))
    )


def _available_substitutes(db: Session, bar: set[int]) -> dict[int, list[int]]:
    """Ингредиент → замены, которые есть: из бара или базовые (по возрастанию id,
    чтобы выбор был стабильным)."""
    result: dict[int, list[int]] = defaultdict(list)
    rows = db.execute(
        select(Substitution.ingredient_id, Substitution.substitute_id)
        .join(Ingredient, Ingredient.id == Substitution.substitute_id)
        .where(
            or_(Substitution.substitute_id.in_(bar), Ingredient.is_basic),
            is_public(Ingredient),
        )
        .order_by(Substitution.ingredient_id, Substitution.substitute_id)
    )
    for ingredient_id, substitute_id in rows:
        result[ingredient_id].append(substitute_id)
    return result


def _candidates(
    db: Session, filters: CocktailFilters, bar: set[int], substitutes: dict[int, list[int]]
) -> list[_Candidate]:
    cocktails, _ = filtered_cocktails(filters)
    rows = db.execute(
        select(
            CocktailIngredient.cocktail_id,
            CocktailIngredient.ingredient_id,
            CocktailIngredient.is_optional,
            Ingredient.is_basic,
            Cocktail.popularity,
        )
        .join(Ingredient, Ingredient.id == CocktailIngredient.ingredient_id)
        .join(Cocktail, Cocktail.id == CocktailIngredient.cocktail_id)
        # Приватный ингредиент в публичном рецепте — ошибка данных: в подборе его нет.
        .where(
            CocktailIngredient.cocktail_id.in_(cocktails.with_only_columns(Cocktail.id)),
            is_public(Ingredient),
        )
        .order_by(CocktailIngredient.cocktail_id, CocktailIngredient.sort_order)
    )
    by_cocktail: dict[int, _Candidate] = {}
    for cocktail_id, ingredient_id, is_optional, is_basic, popularity in rows:
        candidate = by_cocktail.setdefault(cocktail_id, _Candidate(cocktail_id, popularity))
        if is_basic:
            continue
        in_bar = ingredient_id in bar
        substitute = None if in_bar else next(iter(substitutes.get(ingredient_id, ())), None)
        if is_optional:
            continue
        candidate.required += 1
        if in_bar:
            candidate.matched += 1
        elif substitute is not None:
            candidate.matched += 1
            candidate.substitutions.append((ingredient_id, substitute))
        else:
            candidate.missing.append(ingredient_id)
    return list(by_cocktail.values())


def match_cocktails(
    db: Session,
    bar_slugs: Sequence[str],
    filters: CocktailFilters,
    *,
    locale: str,
    max_missing: int,
    missing: int | None,
    offset: int,
    limit: int,
) -> MatchOutcome:
    counts = [0] * (max_missing + 1)
    bar = _bar_ids(db, bar_slugs)
    if not bar:
        return MatchOutcome(items=[], total=0, counts=counts)

    substitutes = _available_substitutes(db, bar)
    found = [
        candidate
        for candidate in _candidates(db, filters, bar, substitutes)
        if candidate.matched > 0 and len(candidate.missing) <= max_missing
    ]
    for candidate in found:
        counts[len(candidate.missing)] += 1
    if missing is not None:
        found = [candidate for candidate in found if len(candidate.missing) == missing]
    found.sort(key=lambda candidate: candidate.sort_key)
    page = found[offset : offset + limit]
    return MatchOutcome(items=_serialize(db, page, locale), total=len(found), counts=counts)


def _serialize(db: Session, page: list[_Candidate], locale: str) -> list[MatchResult]:
    if not page:
        return []
    cocktails = {
        cocktail.id: cocktail
        for cocktail in db.scalars(
            select(Cocktail)
            .where(Cocktail.id.in_([c.cocktail_id for c in page]))
            .options(*cocktail_list_options())
        )
    }
    ingredient_ids = {i for c in page for i in c.missing} | {
        i for c in page for pair in c.substitutions for i in pair
    }
    refs: dict[int, IngredientRef] = {
        ingredient.id: ingredient_ref(ingredient, locale)
        for ingredient in db.scalars(
            select(Ingredient)
            .where(Ingredient.id.in_(ingredient_ids))
            .options(selectinload(Ingredient.translations))
        )
    }
    return [
        MatchResult(
            cocktail=cocktail_summary(cocktails[c.cocktail_id], locale),
            missing=[refs[i] for i in c.missing],
            substitutions=[
                UsedSubstitution(ingredient=refs[ingredient], substitute=refs[substitute])
                for ingredient, substitute in c.substitutions
            ],
            matched=c.matched,
            required=c.required,
        )
        for c in page
    ]
