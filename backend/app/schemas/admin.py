"""Админка (SPEC §2, §6 «Админка»): публичный контент на всех языках как есть,
без фолбэков, с отметкой проверки перевода `is_reviewed`.

Переводы передаются словарём `{locale: …}`; английский обязателен — на него
падают непереведённые языки (как в импорте).
"""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator

from app.core.constants import DEFAULT_LOCALE, DIFFICULTY_RANGE, ROLES, TAG_KINDS
from app.schemas.auth import LocaleCode, StrictModel, no_control_chars
from app.schemas.recipes import (
    MAX_RECIPE_LINES,
    MAX_RECIPE_STEPS,
    Description,
    Glass,
    Method,
    Name,
    Step,
    Unit,
)

# Публичный slug — без «--» (это пространство приватных записей, этап 9).
PublicSlug = Annotated[
    str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=1, max_length=100)
]
ShortSlug = Annotated[
    str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=1, max_length=64)
]
# Картинка: загруженная в админке (/media/…) или с TheCocktailDB (как в импорте).
ImageUrl = Annotated[
    str,
    StringConstraints(
        pattern=r"^(/media/[0-9a-f]{32}\.(?:jpg|png|webp)"
        r"|https://www\.thecocktaildb\.com/images/[A-Za-z0-9/_.%()-]+)$",
        max_length=500,
    ),
]
ShortName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    AfterValidator(no_control_chars),
]
CategoryName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(no_control_chars),
]
Note = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=300),
    AfterValidator(no_control_chars),
]
AmountText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
    AfterValidator(no_control_chars),
]


def require_default_locale[T](translations: dict[str, T]) -> dict[str, T]:
    if DEFAULT_LOCALE not in translations:
        raise ValueError(f"the {DEFAULT_LOCALE!r} translation is required")
    return translations


# --- Коктейли ---------------------------------------------------------------


class CocktailTranslationIn(StrictModel):
    name: Name
    description: Description | None = None
    instructions: list[Step] = Field(default_factory=list, max_length=MAX_RECIPE_STEPS)
    is_reviewed: bool = True


class AdminLineIn(StrictModel):
    ingredient: PublicSlug = Field(description="Публичный ингредиент")
    amount: Decimal | None = Field(None, gt=0, le=10000, max_digits=8, decimal_places=2)
    unit: Unit | None = None
    amount_text: AmountText | None = Field(
        None, description="Количество текстом, если не разобрать на число и единицу"
    )
    is_optional: bool = False


class AdminCocktailIn(StrictModel):
    slug: PublicSlug
    translations: Annotated[
        dict[LocaleCode, CocktailTranslationIn], AfterValidator(require_default_locale)
    ]
    glass: Glass | None = None
    method: Method | None = None
    difficulty: int | None = Field(None, ge=DIFFICULTY_RANGE[0], le=DIFFICULTY_RANGE[1])
    abv_estimate: Decimal | None = Field(None, ge=0, le=100, max_digits=4, decimal_places=1)
    popularity: int = Field(0, ge=0, le=1_000_000)
    image_url: ImageUrl | None = None
    is_alcoholic_override: bool | None = Field(
        None, description="null — по ингредиентам (триггер БД); true/false — вручную"
    )
    tags: list[ShortSlug] = Field(default_factory=list, max_length=20)
    ingredients: list[AdminLineIn] = Field(min_length=1, max_length=MAX_RECIPE_LINES)

    @model_validator(mode="after")
    def check_lines(self) -> Self:
        slugs = [line.ingredient for line in self.ingredients]
        if len(set(slugs)) != len(slugs):
            raise ValueError("an ingredient may appear in a cocktail only once")
        if len(set(self.tags)) != len(self.tags):
            raise ValueError("duplicate tags")
        for line in self.ingredients:
            if line.amount is not None and line.unit is None:
                raise ValueError("amount needs a unit")
            # Как в своих рецептах: единица без числа — только «долить» (top);
            # иначе количество пишется текстом (так его сохраняет импорт).
            if line.amount is None and line.unit not in (None, "top") and not line.amount_text:
                raise ValueError("a unit without an amount must be 'top'")
        return self


class CocktailTranslationOut(BaseModel):
    name: str
    description: str | None
    instructions: list[str]
    is_reviewed: bool


class AdminLineOut(BaseModel):
    ingredient: str
    ingredient_name: str
    amount: float | None
    unit: str | None
    amount_text: str | None
    is_optional: bool


class AdminCocktailOut(BaseModel):
    id: int
    slug: str
    external_id: str | None
    is_alcoholic: bool = Field(description="Итог триггера БД (с учётом переопределения)")
    translations: dict[str, CocktailTranslationOut]
    glass: str | None
    method: str | None
    difficulty: int | None
    abv_estimate: float | None
    popularity: int
    image_url: str | None
    is_alcoholic_override: bool | None
    tags: list[str]
    ingredients: list[AdminLineOut]
    favorite_count: int = Field(0, description="У скольких пользователей в избранном")
    rating_count: int = Field(0, description="Сколько оценок и заметок")
    updated_at: datetime


# Состояние перевода в списках: проверен, черновик (машинный), нет.
TranslationState = Literal["reviewed", "draft", "missing"]


class AdminListItem(BaseModel):
    id: int
    slug: str
    name: str = Field(description="Название на языке запроса (или английское)")
    external_id: str | None = None
    is_alcoholic: bool
    translations: dict[str, TranslationState]


class AdminPage(BaseModel):
    items: list[AdminListItem]
    total: int
    page: int
    page_size: int


# --- Ингредиенты --------------------------------------------------------------


class IngredientTranslationIn(StrictModel):
    name: Name
    description: Description | None = None
    is_reviewed: bool = True


class AdminIngredientIn(StrictModel):
    slug: PublicSlug
    translations: Annotated[
        dict[LocaleCode, IngredientTranslationIn], AfterValidator(require_default_locale)
    ]
    category: ShortSlug | None = None
    is_alcoholic: bool = False
    abv: Decimal | None = Field(None, ge=0, le=100, max_digits=4, decimal_places=1)
    is_basic: bool = Field(False, description="Базовый (вода, лёд, сахар): подбор его не требует")
    image_url: ImageUrl | None = None

    @model_validator(mode="after")
    def check_abv(self) -> Self:
        if self.abv is not None and not self.is_alcoholic:
            raise ValueError("abv is only for alcoholic ingredients")
        return self


class IngredientTranslationOut(BaseModel):
    name: str
    description: str | None
    is_reviewed: bool


class AdminIngredientOut(BaseModel):
    id: int
    slug: str
    external_id: str | None
    translations: dict[str, IngredientTranslationOut]
    category: str | None
    is_alcoholic: bool
    abv: float | None
    is_basic: bool
    image_url: str | None
    cocktail_count: int = Field(description="В скольких публичных коктейлях")
    private_recipe_count: int = Field(
        description="В скольких личных рецептах пользователей (удалить тогда нельзя)"
    )
    updated_at: datetime


# --- Категории и теги ---------------------------------------------------------


class AdminCategoryIn(StrictModel):
    slug: ShortSlug
    sort_order: int = Field(0, ge=0, le=10_000)
    translations: Annotated[dict[LocaleCode, CategoryName], AfterValidator(require_default_locale)]


class AdminCategoryOut(BaseModel):
    id: int
    slug: str
    sort_order: int
    translations: dict[str, str]
    ingredient_count: int = Field(description="Ингредиентов с ней, включая личные")


class AdminTagIn(StrictModel):
    slug: ShortSlug
    kind: Literal[TAG_KINDS]  # type: ignore[valid-type]
    translations: Annotated[dict[LocaleCode, ShortName], AfterValidator(require_default_locale)]


class AdminTagOut(BaseModel):
    id: int
    slug: str
    kind: str
    translations: dict[str, str]
    cocktail_count: int


# --- Замены -----------------------------------------------------------------


class AdminSubstitutionIn(StrictModel):
    notes: dict[LocaleCode, Note] = Field(default_factory=dict)


class AdminSubstitutionOut(BaseModel):
    ingredient: str
    ingredient_name: str
    substitute: str
    substitute_name: str
    notes: dict[str, str]


# --- Очередь переводов -------------------------------------------------------


class TranslationQueueItem(BaseModel):
    entity: Literal["cocktail", "ingredient"]
    id: int
    slug: str
    source_name: str = Field(description="Английское название")
    name: str | None = Field(description="Название на проверяемом языке; null — перевода нет")
    state: TranslationState


class TranslationQueue(BaseModel):
    items: list[TranslationQueueItem]
    total: int
    page: int
    page_size: int


# --- Импорт, фото, пользователи ------------------------------------------------


class ImportStatus(BaseModel):
    state: Literal["idle", "running", "done", "failed"]
    started_at: datetime | None
    finished_at: datetime | None
    summary: str | None = Field(description="Отчёт импорта или текст ошибки")


class UploadOut(BaseModel):
    url: str


class AdminUserOut(BaseModel):
    id: int
    email: str
    display_name: str | None
    role: str
    email_verified: bool
    created_at: datetime


class AdminUserPage(BaseModel):
    items: list[AdminUserOut]
    total: int
    page: int
    page_size: int


class RoleIn(StrictModel):
    role: Literal[ROLES]  # type: ignore[valid-type]
