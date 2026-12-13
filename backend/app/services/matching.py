"""Подбор «что приготовить из моего бара» (SPEC §4.1).

Вошедшему (``filters.viewer_id``) подбираются и его рецепты, а его приватные
ингредиенты в баре засчитываются.

Правила:
- базовые ингредиенты (`is_basic`: лёд, вода, сахар…) есть всегда;
- опциональные строки рецепта не бывают «недостающими»;
- ингредиент есть, если он в баре или есть его замена (тогда она в `substitutions`):
  сначала ищем замену в баре, потом базовую (сахарный сироп → сахар);
- коктейль попадает в выдачу, только если в нём есть что-то именно из бара — сам
  ингредиент или замена из бара. Базовые и базовые замены не в счёт: иначе бар из
  одной мяты «подбирал» бы всё, где есть сахарный сироп;
- не хватает не больше `max_missing`;
- порядок: меньше недостающих → больше доля имеющихся → популярнее.

Кандидатов сужает SQL (коктейли, где есть ингредиент бара или то, что им заменяется),
дальше считается в Python по строкам рецептов: логика с заменами остаётся читаемой,
а строк немного.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.models import Cocktail, CocktailIngredient, Ingredient, Substitution
from app.models.visibility import visible_to
from app.schemas.catalog import IngredientRef, MatchResult, UsedSubstitution
from app.services.catalog import (
    CocktailFilters,
    cocktail_list_options,
    cocktail_summary,
    filtered_cocktails,
    ingredient_ref,
    resolve_query_mode,
    visible_ingredient,
)


@dataclass
class _Candidate:
    cocktail_id: int
    popularity: int
    matched: int = 0
    required: int = 0
    # Сколько обязательных закрыто баром (сам ингредиент или замена из бара).
    from_bar: int = 0
    missing: list[int] = field(default_factory=list)
    # (ингредиент рецепта, замена)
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


def _bar_ids(
    db: Session, slugs: Sequence[str], include_alcoholic: bool, viewer_id: int | None
) -> set[int]:
    if not slugs:
        return set()
    # Без 18+ алкогольное из бара не участвует — как и везде в каталоге. Базовые есть
    # всегда и «ингредиентом из бара» не считаются, даже если их туда добавили.
    return set(
        db.scalars(
            select(Ingredient.id).where(
                Ingredient.slug.in_(slugs),
                visible_ingredient(include_alcoholic, viewer_id),
                ~Ingredient.is_basic,
            )
        )
    )


def _available_substitutes(
    db: Session, bar: set[int], include_alcoholic: bool, viewer_id: int | None
) -> dict[int, list[tuple[int, bool]]]:
    """Ингредиент → [(замена, из бара ли)], сначала замены из бара, потом базовые;
    внутри — по id, чтобы выбор был стабильным."""
    result: dict[int, list[tuple[int, bool]]] = defaultdict(list)
    rows = db.execute(
        select(Substitution.ingredient_id, Substitution.substitute_id)
        .join(Ingredient, Ingredient.id == Substitution.substitute_id)
        .where(
            or_(Substitution.substitute_id.in_(bar), Ingredient.is_basic),
            visible_ingredient(include_alcoholic, viewer_id),
        )
    )
    for ingredient_id, substitute_id in rows:
        result[ingredient_id].append((substitute_id, substitute_id in bar))
    for options in result.values():
        options.sort(key=lambda option: (not option[1], option[0]))
    return result


def _candidates(
    db: Session,
    filters: CocktailFilters,
    bar: set[int],
    substitutes: dict[int, list[tuple[int, bool]]],
) -> list[_Candidate]:
    cocktails, _ = filtered_cocktails(resolve_query_mode(db, filters))
    # Только коктейли, где хоть что-то закрывается баром: ингредиент из бара или
    # ингредиент, у которого замена из бара. Остальные заведомо не попадут в выдачу.
    covered_by_bar = bar | {
        ingredient
        for ingredient, options in substitutes.items()
        if any(in_bar for _, in_bar in options)
    }
    relevant = select(CocktailIngredient.cocktail_id).where(
        CocktailIngredient.ingredient_id.in_(covered_by_bar)
    )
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
        # Чужой приватный ингредиент в рецепте — ошибка данных: в подборе его нет.
        .where(
            CocktailIngredient.cocktail_id.in_(cocktails.with_only_columns(Cocktail.id)),
            CocktailIngredient.cocktail_id.in_(relevant),
            visible_to(Ingredient, filters.viewer_id),
        )
        .order_by(CocktailIngredient.cocktail_id, CocktailIngredient.sort_order)
    )
    by_cocktail: dict[int, _Candidate] = {}
    for cocktail_id, ingredient_id, is_optional, is_basic, popularity in rows:
        candidate = by_cocktail.setdefault(cocktail_id, _Candidate(cocktail_id, popularity))
        if is_basic or is_optional:
            continue
        candidate.required += 1
        if ingredient_id in bar:
            candidate.matched += 1
            candidate.from_bar += 1
            continue
        options = substitutes.get(ingredient_id)
        if options:
            substitute, substitute_in_bar = options[0]
            candidate.matched += 1
            candidate.from_bar += substitute_in_bar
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
    bar = _bar_ids(db, bar_slugs, filters.include_alcoholic, filters.viewer_id)
    if not bar:
        return MatchOutcome(items=[], total=0, counts=counts)

    substitutes = _available_substitutes(db, bar, filters.include_alcoholic, filters.viewer_id)
    found = [
        candidate
        for candidate in _candidates(db, filters, bar, substitutes)
        if candidate.from_bar > 0 and len(candidate.missing) <= max_missing
    ]
    for candidate in found:
        counts[len(candidate.missing)] += 1
    if missing is not None:
        found = [candidate for candidate in found if len(candidate.missing) == missing]
    found.sort(key=lambda candidate: candidate.sort_key)
    page = found[offset : offset + limit]
    return MatchOutcome(items=_serialize(db, page, locale), total=len(found), counts=counts)


def missing_ingredients(
    db: Session,
    cocktail_ids: Sequence[int],
    bar_slugs: Sequence[str],
    *,
    user_id: int,
    include_alcoholic: bool,
) -> dict[int, list[int]]:
    """Чего не хватает в баре для каждого коктейля — по тем же правилам, что и в
    подборе: базовые есть всегда, опциональные не нужны, замена из бара или базовая
    закрывает ингредиент. Для списка покупок."""
    bar = _bar_ids(db, bar_slugs, include_alcoholic, user_id)
    substitutes = _available_substitutes(db, bar, include_alcoholic, user_id)
    result: dict[int, list[int]] = {cocktail_id: [] for cocktail_id in cocktail_ids}
    conditions = [
        CocktailIngredient.cocktail_id.in_(cocktail_ids),
        ~CocktailIngredient.is_optional,
        ~Ingredient.is_basic,
        # Чужой приватный ингредиент в рецепте — ошибка данных, в список не попадает.
        visible_to(Ingredient, user_id),
    ]
    if not include_alcoholic:
        # Без 18+ алкогольное в список не добавляем: там оно всё равно было бы скрыто.
        conditions.append(~Ingredient.is_alcoholic)
    rows = db.execute(
        select(CocktailIngredient.cocktail_id, CocktailIngredient.ingredient_id)
        .join(Ingredient, Ingredient.id == CocktailIngredient.ingredient_id)
        .where(*conditions)
        .order_by(CocktailIngredient.cocktail_id, CocktailIngredient.sort_order)
    )
    for cocktail_id, ingredient_id in rows:
        if ingredient_id in bar or substitutes.get(ingredient_id):
            continue
        if ingredient_id not in result[cocktail_id]:
            result[cocktail_id].append(ingredient_id)
    return result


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
