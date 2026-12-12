"""Синхронизация ORM-объектов с Cocktail.is_alcoholic, который считает триггер БД.

Триггеры (миграция compute_cocktail_is_alcoholic) пересчитывают флаг при любом изменении
рецепта, ингредиента или is_alcoholic_override. Загруженные в сессию объекты Cocktail при
этом остаются со старым значением, поэтому после flush, затронувшего каталог, их поле
is_alcoholic помечается устаревшим и перечитывается из БД при следующем обращении.
"""

from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models.catalog import Cocktail, CocktailIngredient, Ingredient

_CATALOG_TYPES = (Cocktail, CocktailIngredient, Ingredient)
_TOUCHED_KEY = "catalog_touched"


@event.listens_for(Session, "before_flush")
def _remember_catalog_changes(session: Session, _flush_context: Any, _instances: Any) -> None:
    if any(
        isinstance(obj, _CATALOG_TYPES) for obj in (*session.new, *session.dirty, *session.deleted)
    ):
        session.info[_TOUCHED_KEY] = True


@event.listens_for(Session, "after_flush_postexec")
def _expire_is_alcoholic(session: Session, _flush_context: Any) -> None:
    if not session.info.pop(_TOUCHED_KEY, False):
        return
    for obj in list(session.identity_map.values()):
        if isinstance(obj, Cocktail):
            session.expire(obj, ["is_alcoholic"])
