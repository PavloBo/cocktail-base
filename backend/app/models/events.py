"""Автоматический пересчёт Cocktail.is_alcoholic перед каждым flush.

Пересчитываются коктейли, у которых изменились сами поля или состав, а также все
коктейли с ингредиентом, у которого поменялся флаг is_alcoholic.
"""

from typing import Any

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.models.catalog import Cocktail, CocktailIngredient, Ingredient


@event.listens_for(Session, "before_flush")
def recompute_cocktail_alcoholic(session: Session, _flush_context: Any, _instances: Any) -> None:
    affected: set[Cocktail] = set()

    for obj in (*session.new, *session.dirty):
        if isinstance(obj, Cocktail):
            affected.add(obj)
        elif isinstance(obj, CocktailIngredient):
            if obj.cocktail is not None:
                affected.add(obj.cocktail)
        elif (
            isinstance(obj, Ingredient)
            and obj in session.dirty
            and inspect(obj).attrs.is_alcoholic.history.has_changes()
        ):
            affected.update(link.cocktail for link in obj.cocktail_links if link.cocktail)

    for cocktail in affected:
        if cocktail in session.deleted:
            continue
        # Связь могла быть задана только через ingredient_id — догружаем объект.
        for link in cocktail.ingredients:
            if link.ingredient is None and link.ingredient_id is not None:
                link.ingredient = session.get(Ingredient, link.ingredient_id)
        value = cocktail.compute_is_alcoholic()
        if cocktail.is_alcoholic != value:
            cocktail.is_alcoholic = value
