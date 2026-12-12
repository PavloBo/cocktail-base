"""Импорт коктейлей и ингредиентов TheCocktailDB в публичный каталог.

Правила:
- идемпотентность по ``external_id``: уже импортированные записи не меняются, поэтому
  повторный запуск ничего не дублирует и не затирает правки админки;
- запись с тем же slug, но без ``external_id`` (сид или созданная вручную) не
  дублируется: к ней привязывается ``external_id``, и заполняются только пустые поля;
- только английский перевод (оригинал источника); RU/UK — этап 11;
- ``is_alcoholic`` коктейля считает триггер БД. Если источник называет коктейль
  алкогольным, а алкогольных ингредиентов не нашлось, ставится переопределение
  ``is_alcoholic_override = true`` — для гейта 18+ ошибаемся в безопасную сторону.
"""

from collections import Counter
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.importers.cocktaildb.mapping import (
    ALCOHOLIC_OVERRIDES,
    BASIC,
    DEFAULT_ABV_BY_CATEGORY,
    DILUTION,
    EXTRA_CATEGORIES,
    EXTRA_TAGS,
    LIQUID_CATEGORIES,
    PART_ML,
    SYNONYMS,
    TOP_ML,
    drink_tags,
    infer_difficulty,
    infer_method,
    ingredient_category,
    ingredient_is_alcoholic,
    map_glass,
    normalize_name,
    parse_abv,
    slugify,
    split_steps,
)
from app.importers.cocktaildb.measures import Measure, parse_measure
from app.importers.cocktaildb.source import Drink, Source, ingredient_image_url
from app.models import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    Ingredient,
    IngredientCategory,
    IngredientCategoryTranslation,
    IngredientTranslation,
    Tag,
    TagTranslation,
)
from app.models.visibility import is_public
from app.seed_data import CATEGORIES as SEED_CATEGORIES
from app.seed_data import TAGS as SEED_TAGS

MAX_LINES = 15
IBA_POPULARITY = 30  # ниже курируемых коктейлей сида (40–100)
PLURALS = {
    "category": "categories",
    "tag": "tags",
    "ingredient": "ingredients",
    "cocktail": "cocktails",
}
SMALL_UNITS = {"dash", "drop", "splash", "pinch", "tsp", "tbsp"}


@dataclass
class Report:
    created: Counter[str] = field(default_factory=Counter)
    linked: Counter[str] = field(default_factory=Counter)
    unchanged: Counter[str] = field(default_factory=Counter)
    warnings: Counter[str] = field(default_factory=Counter)

    def summary(self) -> str:
        lines = []
        for entity in ("category", "tag", "ingredient", "cocktail"):
            lines.append(
                f"{PLURALS[entity]:12} created={self.created[entity]:4} "
                f"linked={self.linked[entity]:4} unchanged={self.unchanged[entity]:4}"
            )
        if self.warnings:
            lines.append("warnings: " + ", ".join(f"{k}={v}" for k, v in self.warnings.items()))
        return "\n".join(lines)


@dataclass
class Line:
    ingredient: Ingredient
    measure: Measure


class CocktailDBImporter:
    def __init__(self, session: Session, source: Source):
        self.session = session
        self.source = source
        self.report = Report()
        self.categories: dict[str, IngredientCategory] = {}
        self.tags: dict[str, Tag] = {}
        self.ingredients_by_key: dict[str, Ingredient] = {}
        self.ingredients_by_ext: dict[str, Ingredient] = {}
        self.ingredients_by_slug: dict[str, Ingredient] = {}
        self.cocktails_by_ext: dict[str, Cocktail] = {}
        self.cocktails_by_slug: dict[str, Cocktail] = {}

    # --- Загрузка существующего ------------------------------------------------

    def _preload(self) -> None:
        for category in self.session.scalars(
            select(IngredientCategory).options(selectinload(IngredientCategory.translations))
        ):
            self.categories[category.slug] = category
        for tag in self.session.scalars(select(Tag)):
            self.tags[tag.slug] = tag
        for ingredient in self.session.scalars(
            select(Ingredient)
            .where(is_public(Ingredient))
            .options(selectinload(Ingredient.translations), selectinload(Ingredient.category))
        ):
            self.ingredients_by_slug[ingredient.slug] = ingredient
            if ingredient.external_id:
                self.ingredients_by_ext[ingredient.external_id] = ingredient
        for cocktail in self.session.scalars(
            select(Cocktail).where(is_public(Cocktail)).options(selectinload(Cocktail.translations))
        ):
            self.cocktails_by_slug[cocktail.slug] = cocktail
            if cocktail.external_id:
                self.cocktails_by_ext[cocktail.external_id] = cocktail

    def _ensure_categories(self) -> None:
        # Импорт самодостаточен: на пустой базе создаёт и категории из сида.
        required = {c.slug: (c.sort_order, c.names) for c in SEED_CATEGORIES} | EXTRA_CATEGORIES
        for slug, (sort_order, names) in required.items():
            if slug in self.categories:
                self.report.unchanged["category"] += 1
                continue
            category = IngredientCategory(slug=slug, sort_order=sort_order)
            for locale, name in names.items():
                category.translations[locale] = IngredientCategoryTranslation(
                    locale=locale, name=name
                )
            self.session.add(category)
            self.categories[slug] = category
            self.report.created["category"] += 1

    def _ensure_tags(self) -> None:
        required = {t.slug: (t.kind, t.names) for t in SEED_TAGS} | EXTRA_TAGS
        for slug, (kind, names) in required.items():
            if slug in self.tags:
                self.report.unchanged["tag"] += 1
                continue
            tag = Tag(slug=slug, kind=kind)
            for locale, name in names.items():
                tag.translations[locale] = TagTranslation(locale=locale, name=name)
            self.session.add(tag)
            self.tags[slug] = tag
            self.report.created["tag"] += 1

    # --- Ингредиенты ---------------------------------------------------------

    def ingredient(self, raw_name: str) -> Ingredient:
        key = normalize_name(raw_name)
        if key in self.ingredients_by_key:
            return self.ingredients_by_key[key]

        info = self.source.ingredient(raw_name.strip())
        external_id = str(info["idIngredient"]) if info and info.get("idIngredient") else None
        display_name = " ".join((info or {}).get("strIngredient", raw_name).split())

        ingredient = self.ingredients_by_ext.get(external_id) if external_id else None
        if ingredient is not None:
            self.report.unchanged["ingredient"] += 1
        else:
            slug = SYNONYMS.get(key) or slugify(display_name)
            existing = self.ingredients_by_slug.get(slug)
            if existing is not None and (existing.external_id in (None, external_id)):
                ingredient = existing
                if existing.external_id is None and external_id:
                    self._link_ingredient(existing, external_id, display_name, info)
                else:
                    self.report.unchanged["ingredient"] += 1
            else:
                if existing is not None:
                    slug = f"{slug}-{external_id or 'x'}"[:100]
                ingredient = self._create_ingredient(slug, key, external_id, display_name, info)

        self.ingredients_by_key[key] = ingredient
        return ingredient

    def _link_ingredient(
        self, ingredient: Ingredient, external_id: str, name: str, info: dict | None
    ) -> None:
        ingredient.external_id = external_id
        self.ingredients_by_ext[external_id] = ingredient
        if not ingredient.image_url:
            ingredient.image_url = ingredient_image_url(name)
        english = ingredient.translations.get("en")
        description = (info or {}).get("strDescription")
        if english is not None and not english.description and description:
            english.description = description.strip()
        self.report.linked["ingredient"] += 1

    def _create_ingredient(
        self,
        slug: str,
        key: str,
        external_id: str | None,
        name: str,
        info: dict | None,
    ) -> Ingredient:
        info = info or {}
        source_type = info.get("strType")
        is_alcoholic = ingredient_is_alcoholic(key, info.get("strAlcohol"), source_type)
        is_basic = key in BASIC and not is_alcoholic
        abv = ALCOHOLIC_OVERRIDES.get(key) or parse_abv(info.get("strABV"))
        ingredient = Ingredient(
            slug=slug,
            external_id=external_id,
            is_alcoholic=is_alcoholic,
            is_basic=is_basic,
            abv=abv if is_alcoholic else None,
            image_url=ingredient_image_url(name),
            category=self.categories[ingredient_category(key, source_type, is_basic)],
        )
        description = (info.get("strDescription") or "").strip() or None
        ingredient.translations["en"] = IngredientTranslation(
            locale="en", name=name, description=description, is_reviewed=True
        )
        self.session.add(ingredient)
        self.ingredients_by_slug[slug] = ingredient
        if external_id:
            self.ingredients_by_ext[external_id] = ingredient
        self.report.created["ingredient"] += 1
        return ingredient

    # --- Коктейли ------------------------------------------------------------

    def lines(self, drink: Drink) -> list[Line]:
        """Строки рецепта; повторы одного ингредиента склеиваются в одну строку."""
        merged: dict[int, Line] = {}
        order: list[int] = []
        for index in range(1, MAX_LINES + 1):
            name = drink.get(f"strIngredient{index}")
            if not name or not name.strip():
                continue
            ingredient = self.ingredient(name)
            measure = parse_measure(drink.get(f"strMeasure{index}"))
            key = id(ingredient)
            if key not in merged:
                merged[key] = Line(ingredient, measure)
                order.append(key)
                continue
            self.report.warnings["merged duplicate lines"] += 1
            first = merged[key].measure
            amount = first.amount
            if first.unit == measure.unit and first.amount and measure.amount:
                amount = first.amount + measure.amount
            text = " + ".join(t for t in (first.text, measure.text) if t) or None
            merged[key].measure = Measure(
                amount, first.unit, text, first.is_optional and measure.is_optional
            )
        return [merged[key] for key in order]

    def cocktail(self, drink: Drink) -> None:
        external_id = str(drink["idDrink"])
        if external_id in self.cocktails_by_ext:
            self.report.unchanged["cocktail"] += 1
            return
        name = " ".join((drink.get("strDrink") or "").split())
        if not name:
            self.report.warnings["drinks without name"] += 1
            return

        slug = slugify(name)
        existing = self.cocktails_by_slug.get(slug)
        lines = self.lines(drink)  # ингредиенты нужны и при привязке — чтобы были в каталоге
        if existing is not None and existing.external_id is None:
            existing.external_id = external_id
            if not existing.image_url:
                existing.image_url = drink.get("strDrinkThumb")
            self.cocktails_by_ext[external_id] = existing
            self.report.linked["cocktail"] += 1
            return
        if existing is not None:
            slug = f"{slug}-{external_id}"[:100]

        instructions = drink.get("strInstructions")
        method = infer_method(instructions)
        glass, known = map_glass(drink.get("strGlass"))
        if not known:
            self.report.warnings[f"unknown glass: {drink.get('strGlass')}"] += 1
        iba = drink.get("strIBA")

        cocktail = Cocktail(
            slug=slug,
            external_id=external_id,
            glass=glass,
            method=method,
            difficulty=infer_difficulty(method, len(lines)),
            abv_estimate=estimate_abv(lines, method),
            image_url=drink.get("strDrinkThumb"),
            popularity=IBA_POPULARITY if iba else 0,
            tags=[
                self.tags[tag]
                for tag in drink_tags(drink.get("strCategory"), iba, drink.get("strTags"))
            ],
        )
        cocktail.translations["en"] = CocktailTranslation(
            locale="en", name=name, instructions=split_steps(instructions), is_reviewed=True
        )
        has_alcoholic = any(line.ingredient.is_alcoholic for line in lines)
        if (drink.get("strAlcoholic") or "").strip().lower() == "alcoholic" and not has_alcoholic:
            cocktail.is_alcoholic_override = True
            self.report.warnings["alcoholic by source only (override)"] += 1
        cocktail.ingredients = [
            CocktailIngredient(
                ingredient=line.ingredient,
                amount=line.measure.amount,
                unit=line.measure.unit,
                amount_text=line.measure.text,
                is_optional=line.measure.is_optional,
                sort_order=order,
            )
            for order, line in enumerate(lines)
        ]
        unparsed = sum(1 for line in lines if line.measure.text and line.measure.unit is None)
        if unparsed:
            self.report.warnings["measures kept as text"] += unparsed

        self.session.add(cocktail)
        self.cocktails_by_slug[slug] = cocktail
        self.cocktails_by_ext[external_id] = cocktail
        self.report.created["cocktail"] += 1

    def run(self) -> Report:
        self._preload()
        self._ensure_categories()
        self._ensure_tags()
        for drink in self.source.drinks():
            self.cocktail(drink)
        self.session.flush()
        return self.report


def category_of(ingredient: Ingredient) -> str:
    return ingredient.category.slug if ingredient.category else ""


def estimate_abv(lines: list[Line], method: str) -> Decimal | None:
    """Примерная крепость готового коктейля с учётом разбавления льдом.

    None, если объём алкогольной части неизвестен (например, «1 bottle»).
    """
    if not any(line.ingredient.is_alcoholic for line in lines):
        return Decimal(0)
    volume = Decimal(0)
    alcohol = Decimal(0)
    for line in lines:
        ingredient, measure = line.ingredient, line.measure
        if measure.unit == "ml" and measure.amount:
            ml = measure.amount
        elif measure.unit == "part" and measure.amount:
            ml = measure.amount * PART_ML
        elif measure.unit == "top":
            ml = TOP_ML
        elif ingredient.is_alcoholic and measure.unit not in SMALL_UNITS:
            return None
        elif measure.amount is None and category_of(ingredient) in LIQUID_CATEGORIES:
            ml = TOP_ML  # «долить»: сок или газировка без объёма
        else:
            continue
        abv = Decimal(0)
        if ingredient.is_alcoholic:
            abv = ingredient.abv or DEFAULT_ABV_BY_CATEGORY.get(
                category_of(ingredient), Decimal(40)
            )
        volume += ml
        alcohol += ml * abv / 100
    if volume == 0:
        return None
    result = alcohol / (volume * DILUTION.get(method, Decimal(1))) * 100
    return min(result, Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def import_cocktaildb(session: Session, source: Source) -> Report:
    return CocktailDBImporter(session, source).run()
