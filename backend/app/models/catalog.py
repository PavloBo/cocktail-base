"""Публичный каталог: категории, ингредиенты, коктейли, замены, теги и их переводы.

Переводы лежат в отдельных таблицах с первичным ключом (сущность, locale) и доступны
как словарь: ``cocktail.translations["ru"].name``. Записи с ``owner_id`` — приватные
(свои рецепты пользователя, этап 9); у публичных ``owner_id IS NULL``.
"""

from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.orm.collections import attribute_keyed_dict

from app.core.constants import (
    DIFFICULTY_RANGE,
    GLASSES,
    LOCALES,
    METHODS,
    PRIVATE_SLUG_SEPARATOR,
    TAG_KINDS,
    UNITS,
    sql_in,
)
from app.db.base import Base, CreatedAtMixin, TimestampMixin

LOCALE_CHECK = sql_in("locale", LOCALES)


def search_normalize(value: Any) -> Any:
    """SQL-функция search_normalize (миграция add_catalog_search): lower + ё→е.

    Поиск сравнивает нормализованные строки, чтобы «черныи»/«чёрный» и регистр не мешали.
    """
    return func.search_normalize(value)


def trgm_index(name: str, column: str) -> Index:
    """GIN-индекс pg_trgm по нормализованному названию — для нечёткого поиска."""
    return Index(
        name,
        search_normalize(text(column)).label("normalized"),
        postgresql_using="gin",
        postgresql_ops={"normalized": "gin_trgm_ops"},
    )


def slug_indexes(table: str) -> tuple[Index, CheckConstraint]:
    """Slug уникален во всей таблице; «--» есть ровно у приватных (PRIVATE_SLUG_SEPARATOR)."""
    return (
        Index(f"uq_{table}_slug", "slug", unique=True),
        CheckConstraint(
            f"(owner_id IS NULL) = (strpos(slug, '{PRIVATE_SLUG_SEPARATOR}') = 0)",
            name="slug_namespace",
        ),
    )


# --- Категории ингредиентов -------------------------------------------------


class IngredientCategory(Base):
    __tablename__ = "ingredient_categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    translations: Mapped[dict[str, "IngredientCategoryTranslation"]] = relationship(
        collection_class=attribute_keyed_dict("locale"),
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    ingredients: Mapped[list["Ingredient"]] = relationship(back_populates="category")


class IngredientCategoryTranslation(Base):
    __tablename__ = "ingredient_category_translations"
    __table_args__ = (CheckConstraint(LOCALE_CHECK, name="locale"),)

    category_id: Mapped[int] = mapped_column(
        ForeignKey("ingredient_categories.id", ondelete="CASCADE"), primary_key=True
    )
    locale: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))


# --- Ингредиенты ------------------------------------------------------------


class Ingredient(TimestampMixin, Base):
    __tablename__ = "ingredients"
    __table_args__ = (
        *slug_indexes("ingredients"),
        CheckConstraint("abv IS NULL OR (abv >= 0 AND abv <= 100)", name="abv_range"),
        # Базовые ингредиенты (лёд, вода, сахар) считаются всегда имеющимися —
        # алкогольный ингредиент таким быть не может.
        CheckConstraint("NOT (is_alcoholic AND is_basic)", name="basic_not_alcoholic"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100))
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingredient_categories.id", ondelete="SET NULL"), index=True
    )
    is_alcoholic: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    abv: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    is_basic: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    image_url: Mapped[str | None] = mapped_column(String(500))
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    external_id: Mapped[str | None] = mapped_column(String(64), unique=True)

    category: Mapped[IngredientCategory | None] = relationship(back_populates="ingredients")
    translations: Mapped[dict[str, "IngredientTranslation"]] = relationship(
        collection_class=attribute_keyed_dict("locale"),
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # passive_deletes="all": ORM не трогает строки рецептов при удалении ингредиента,
    # и срабатывает ограничение FK в БД (удалять используемый ингредиент нельзя).
    cocktail_links: Mapped[list["CocktailIngredient"]] = relationship(
        back_populates="ingredient", passive_deletes="all"
    )
    substitutions: Mapped[list["Substitution"]] = relationship(
        foreign_keys="Substitution.ingredient_id",
        back_populates="ingredient",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class IngredientTranslation(Base):
    __tablename__ = "ingredient_translations"
    __table_args__ = (
        CheckConstraint(LOCALE_CHECK, name="locale"),
        trgm_index("ix_ingredient_translations_name_search", "name"),
    )

    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("ingredients.id", ondelete="CASCADE"), primary_key=True
    )
    locale: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    # False — машинный черновик перевода, ещё не вычитан (этап 11).
    is_reviewed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


# --- Замены ингредиентов -----------------------------------------------------


class Substitution(Base):
    """Ингредиент ``ingredient`` можно заменить на ``substitute``."""

    __tablename__ = "substitutions"
    __table_args__ = (CheckConstraint("ingredient_id <> substitute_id", name="not_self"),)

    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("ingredients.id", ondelete="CASCADE"), primary_key=True
    )
    substitute_id: Mapped[int] = mapped_column(
        ForeignKey("ingredients.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # Примечание по локалям: {"ru": "...", "uk": "...", "en": "..."}
    notes: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )

    ingredient: Mapped[Ingredient] = relationship(
        foreign_keys=[ingredient_id], back_populates="substitutions"
    )
    substitute: Mapped[Ingredient] = relationship(foreign_keys=[substitute_id])


# --- Теги -------------------------------------------------------------------

cocktail_tags = Table(
    "cocktail_tags",
    Base.metadata,
    Column("cocktail_id", ForeignKey("cocktails.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (CheckConstraint(sql_in("kind", TAG_KINDS), name="kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(16))

    translations: Mapped[dict[str, "TagTranslation"]] = relationship(
        collection_class=attribute_keyed_dict("locale"),
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class TagTranslation(Base):
    __tablename__ = "tag_translations"
    __table_args__ = (CheckConstraint(LOCALE_CHECK, name="locale"),)

    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)
    locale: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))


# --- Коктейли ---------------------------------------------------------------


class Cocktail(TimestampMixin, Base):
    __tablename__ = "cocktails"
    __table_args__ = (
        *slug_indexes("cocktails"),
        CheckConstraint(
            "abv_estimate IS NULL OR (abv_estimate >= 0 AND abv_estimate <= 100)",
            name="abv_range",
        ),
        CheckConstraint(f"method IS NULL OR {sql_in('method', METHODS)}", name="method"),
        CheckConstraint(f"glass IS NULL OR {sql_in('glass', GLASSES)}", name="glass"),
        CheckConstraint(
            f"difficulty IS NULL OR difficulty BETWEEN {DIFFICULTY_RANGE[0]} AND "
            f"{DIFFICULTY_RANGE[1]}",
            name="difficulty",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100))
    # Только для чтения: вычисляет триггер БД (миграция compute_cocktail_is_alcoholic) —
    # COALESCE(is_alcoholic_override, есть ли в рецепте алкогольный ингредиент).
    # Триггер срабатывает при любом изменении (ORM, Core, импорт), запись значения
    # из приложения всё равно перезаписывается. ORM-объекты обновляются после flush
    # (см. app.models.events).
    is_alcoholic: Mapped[bool] = mapped_column(Boolean, server_default="false", index=True)
    is_alcoholic_override: Mapped[bool | None] = mapped_column(Boolean)
    abv_estimate: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    glass: Mapped[str | None] = mapped_column(String(32))
    method: Mapped[str | None] = mapped_column(String(16))
    difficulty: Mapped[int | None] = mapped_column(SmallInteger)
    image_url: Mapped[str | None] = mapped_column(String(500))
    popularity: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Просмотры страницы коктейля за 30 дней (статистика, этап 12); «популярные» —
    # сначала по ним, затем по редакционной popularity.
    views_30d: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    external_id: Mapped[str | None] = mapped_column(String(64), unique=True)

    translations: Mapped[dict[str, "CocktailTranslation"]] = relationship(
        collection_class=attribute_keyed_dict("locale"),
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    ingredients: Mapped[list["CocktailIngredient"]] = relationship(
        back_populates="cocktail",
        order_by="CocktailIngredient.sort_order",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    tags: Mapped[list[Tag]] = relationship(secondary=cocktail_tags, passive_deletes=True)


class CocktailTranslation(Base):
    __tablename__ = "cocktail_translations"
    __table_args__ = (
        CheckConstraint(LOCALE_CHECK, name="locale"),
        trgm_index("ix_cocktail_translations_name_search", "name"),
    )

    cocktail_id: Mapped[int] = mapped_column(
        ForeignKey("cocktails.id", ondelete="CASCADE"), primary_key=True
    )
    locale: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    # Шаги приготовления по порядку.
    instructions: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'::text[]")
    )
    is_reviewed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class CocktailIngredient(Base):
    __tablename__ = "cocktail_ingredients"
    __table_args__ = (
        CheckConstraint("amount IS NULL OR amount > 0", name="amount_positive"),
        CheckConstraint(f"unit IS NULL OR {sql_in('unit', UNITS)}", name="unit"),
    )

    cocktail_id: Mapped[int] = mapped_column(
        ForeignKey("cocktails.id", ondelete="CASCADE"), primary_key=True
    )
    # NO ACTION: нельзя удалить ингредиент, пока он используется в рецептах. Проверка —
    # в конце команды, а не сразу (как у RESTRICT): удаление пользователя каскадом
    # убирает и его ингредиенты, и его рецепты с ними, порядок каскадов не важен.
    # Чужой приватный ингредиент в рецепт не попадёт — это держит триггер БД
    # (миграция private_records_stay_with_owner).
    ingredient_id: Mapped[int] = mapped_column(
        ForeignKey("ingredients.id"), primary_key=True, index=True
    )
    # Количество в единицах unit (UNITS: объём — всегда ml); NULL — «по вкусу» / «долить».
    amount: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    unit: Mapped[str | None] = mapped_column(String(16))
    # Исходная запись количества, например из TheCocktailDB: "1 1/2 oz".
    amount_text: Mapped[str | None] = mapped_column(String(100))
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")

    cocktail: Mapped[Cocktail] = relationship(back_populates="ingredients")
    ingredient: Mapped[Ingredient] = relationship(back_populates="cocktail_links")


# --- Исключения импорта ------------------------------------------------------


class ImportExclusion(CreatedAtMixin, Base):
    """Коктейль источника, удалённый в админке: повторный импорт его не возвращает."""

    __tablename__ = "import_exclusions"

    external_id: Mapped[str] = mapped_column(String(64), primary_key=True)
