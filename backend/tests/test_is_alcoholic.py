"""cocktails.is_alcoholic считает триггер БД — при любом способе записи."""

from decimal import Decimal

from sqlalchemy import delete, insert, select, update
from sqlalchemy.orm import Session

from app.models import Cocktail, CocktailIngredient, Ingredient
from tests.factories import make_cocktail, make_ingredient


def flag(db: Session, cocktail_id: int) -> bool:
    """Значение прямо из БД, мимо identity map."""
    return bool(db.scalar(select(Cocktail.is_alcoholic).where(Cocktail.id == cocktail_id)))


# --- Через ORM ----------------------------------------------------------------


def test_new_cocktail_gets_flag_from_ingredients(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    lime = make_ingredient(db, "lime-juice")
    assert make_cocktail(db, "daiquiri", [rum, lime]).is_alcoholic is True
    assert make_cocktail(db, "limeade", [lime]).is_alcoholic is False
    assert make_cocktail(db, "empty", []).is_alcoholic is False


def test_adding_and_removing_lines_via_orm(db: Session) -> None:
    lime = make_ingredient(db, "lime-juice")
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    cocktail = make_cocktail(db, "lime-soda", [lime])

    cocktail.ingredients.append(CocktailIngredient(ingredient=rum, sort_order=1))
    db.flush()
    assert cocktail.is_alcoholic is True

    cocktail.ingredients = [link for link in cocktail.ingredients if link.ingredient is lime]
    db.flush()
    assert cocktail.is_alcoholic is False


def test_session_delete_of_line(db: Session) -> None:
    """Регрессия ревью этапа 1: удаление строки через session.delete не пересчитывало флаг."""
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    lime = make_ingredient(db, "lime-juice")
    cocktail = make_cocktail(db, "daiquiri", [rum, lime])
    assert cocktail.is_alcoholic is True

    rum_line = next(link for link in cocktail.ingredients if link.ingredient is rum)
    db.delete(rum_line)
    db.flush()
    assert cocktail.is_alcoholic is False
    assert flag(db, cocktail.id) is False


def test_override_wins(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    cocktail = make_cocktail(db, "daiquiri", [rum])

    cocktail.is_alcoholic_override = False
    db.flush()
    assert cocktail.is_alcoholic is False

    cocktail.is_alcoholic_override = None
    db.flush()
    assert cocktail.is_alcoholic is True


def test_ingredient_flag_change_via_orm(db: Session) -> None:
    bitters = make_ingredient(db, "bitters")
    first = make_cocktail(db, "bitter-soda", [bitters])
    second = make_cocktail(db, "bitter-tonic", [bitters])
    assert (first.is_alcoholic, second.is_alcoholic) == (False, False)

    bitters.is_alcoholic = True
    bitters.abv = Decimal("44.7")
    db.flush()
    assert (first.is_alcoholic, second.is_alcoholic) == (True, True)


def test_manual_write_is_overwritten(db: Session) -> None:
    lime = make_ingredient(db, "lime-juice")
    cocktail = make_cocktail(db, "limeade", [lime])
    cocktail.is_alcoholic = True  # приложение не должно так делать — триггер поправит
    db.flush()
    assert cocktail.is_alcoholic is False


# --- В обход ORM (Core, массовые операции — например, импорт этапа 3) ---------


def test_core_insert_of_line(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    cocktail = make_cocktail(db, "empty", [])
    db.execute(insert(CocktailIngredient).values(cocktail_id=cocktail.id, ingredient_id=rum.id))
    assert flag(db, cocktail.id) is True


def test_core_delete_of_line(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    cocktail = make_cocktail(db, "daiquiri", [rum])
    db.execute(delete(CocktailIngredient).where(CocktailIngredient.cocktail_id == cocktail.id))
    assert flag(db, cocktail.id) is False


def test_core_update_of_ingredient_flag(db: Session) -> None:
    bitters = make_ingredient(db, "bitters")
    cocktail = make_cocktail(db, "bitter-soda", [bitters])
    db.execute(update(Ingredient).where(Ingredient.id == bitters.id).values(is_alcoholic=True))
    assert flag(db, cocktail.id) is True


def test_core_update_moving_line_to_other_cocktail(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    lime = make_ingredient(db, "lime-juice")
    source = make_cocktail(db, "source", [rum])
    target = make_cocktail(db, "target", [lime])
    db.execute(
        update(CocktailIngredient)
        .where(CocktailIngredient.cocktail_id == source.id)
        .values(cocktail_id=target.id)
    )
    assert flag(db, source.id) is False
    assert flag(db, target.id) is True


def test_core_bulk_insert_of_cocktails_and_lines(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    lime = make_ingredient(db, "lime-juice")
    ids = db.scalars(
        insert(Cocktail).returning(Cocktail.id), [{"slug": "bulk-a"}, {"slug": "bulk-b"}]
    ).all()
    db.execute(
        insert(CocktailIngredient),
        [
            {"cocktail_id": ids[0], "ingredient_id": rum.id},
            {"cocktail_id": ids[1], "ingredient_id": lime.id},
        ],
    )
    assert (flag(db, ids[0]), flag(db, ids[1])) == (True, False)


def test_core_override_update(db: Session) -> None:
    rum = make_ingredient(db, "rum", is_alcoholic=True)
    cocktail = make_cocktail(db, "daiquiri", [rum])
    db.execute(
        update(Cocktail).where(Cocktail.id == cocktail.id).values(is_alcoholic_override=False)
    )
    assert flag(db, cocktail.id) is False
