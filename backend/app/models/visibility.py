"""Видимость публичных и приватных записей каталога.

Ingredient и Cocktail с owner_id — приватные (свои рецепты пользователя, этап 9).
Любой запрос каталога для API строится через эти функции, а не через голый
select(Cocktail): так приватные записи не утекают в публичную выдачу.

Таблицы *_translations не содержат owner_id, поэтому поиск по переводам
обязательно соединяется с сущностью и фильтруется через visible_to().
"""

from sqlalchemy import ColumnElement, Select, select

from app.models.catalog import Cocktail, Ingredient

OwnedModel = type[Cocktail] | type[Ingredient]


def is_public(model: OwnedModel) -> ColumnElement[bool]:
    """Условие «публичная запись»."""
    return model.owner_id.is_(None)


def visible_to(model: OwnedModel, user_id: int | None) -> ColumnElement[bool]:
    """Публичные записи плюс приватные записи этого пользователя (гость видит только публичные)."""
    if user_id is None:
        return is_public(model)
    return is_public(model) | (model.owner_id == user_id)


def select_public[M: (Cocktail, Ingredient)](model: type[M]) -> Select[tuple[M]]:
    return select(model).where(is_public(model))


def select_visible[M: (Cocktail, Ingredient)](
    model: type[M], user_id: int | None
) -> Select[tuple[M]]:
    return select(model).where(visible_to(model, user_id))
