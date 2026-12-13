"""Все модели. Импорт этого пакета регистрирует таблицы в Base.metadata
и обработчики событий (пересчёт Cocktail.is_alcoholic)."""

from app.models import events  # noqa: F401
from app.models.analytics import AnalyticsDaily, AnalyticsEvent, AnalyticsSalt
from app.models.catalog import (
    Cocktail,
    CocktailIngredient,
    CocktailTranslation,
    ImportExclusion,
    Ingredient,
    IngredientCategory,
    IngredientCategoryTranslation,
    IngredientTranslation,
    Substitution,
    Tag,
    TagTranslation,
    cocktail_tags,
)
from app.models.personal import Favorite, RatingNote, ShoppingListItem, UserBarItem
from app.models.user import AuthSession, OAuthAccount, User

__all__ = [
    "AnalyticsDaily",
    "AnalyticsEvent",
    "AnalyticsSalt",
    "Cocktail",
    "CocktailIngredient",
    "CocktailTranslation",
    "Favorite",
    "Ingredient",
    "IngredientCategory",
    "IngredientCategoryTranslation",
    "ImportExclusion",
    "IngredientTranslation",
    "AuthSession",
    "OAuthAccount",
    "RatingNote",
    "ShoppingListItem",
    "Substitution",
    "Tag",
    "TagTranslation",
    "User",
    "UserBarItem",
    "cocktail_tags",
]
