"""compute cocktail is_alcoholic in database

cocktails.is_alcoholic = COALESCE(is_alcoholic_override,
                                  recipe contains an alcoholic ingredient)

Maintained by triggers so that every write path (ORM, Core, bulk import, admin,
raw SQL) keeps it correct; the application must not rely on writing it.

Revision ID: e67f5697fe14
Revises: c3d31a370a39
Create Date: 2026-12-12 19:01:36.534837

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e67f5697fe14"
down_revision: str | Sequence[str] | None = "c3d31a370a39"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


UPGRADE_SQL = [
    # BEFORE INSERT/UPDATE on cocktails: (re)compute the flag for the row itself.
    # Any UPDATE of a cocktail recomputes it, so other triggers just "touch" rows.
    """
    CREATE FUNCTION cocktails_compute_is_alcoholic() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        NEW.is_alcoholic := COALESCE(
            NEW.is_alcoholic_override,
            EXISTS (
                SELECT 1
                FROM cocktail_ingredients ci
                JOIN ingredients i ON i.id = ci.ingredient_id
                WHERE ci.cocktail_id = NEW.id AND i.is_alcoholic
            )
        );
        RETURN NEW;
    END;
    $$
    """,
    """
    CREATE TRIGGER cocktails_compute_is_alcoholic
    BEFORE INSERT OR UPDATE ON cocktails
    FOR EACH ROW EXECUTE FUNCTION cocktails_compute_is_alcoholic()
    """,
    # Recipe lines changed: recompute the old and the new cocktail.
    """
    CREATE FUNCTION cocktail_ingredients_touch_cocktail() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        IF TG_OP IN ('UPDATE', 'DELETE') THEN
            UPDATE cocktails SET is_alcoholic = is_alcoholic WHERE id = OLD.cocktail_id;
        END IF;
        IF TG_OP IN ('INSERT', 'UPDATE') THEN
            UPDATE cocktails SET is_alcoholic = is_alcoholic WHERE id = NEW.cocktail_id;
        END IF;
        RETURN NULL;
    END;
    $$
    """,
    """
    CREATE TRIGGER cocktail_ingredients_touch_cocktail
    AFTER INSERT OR UPDATE OR DELETE ON cocktail_ingredients
    FOR EACH ROW EXECUTE FUNCTION cocktail_ingredients_touch_cocktail()
    """,
    # An ingredient became (non-)alcoholic: recompute every cocktail that uses it.
    """
    CREATE FUNCTION ingredients_touch_cocktails() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        UPDATE cocktails SET is_alcoholic = is_alcoholic
        WHERE id IN (
            SELECT cocktail_id FROM cocktail_ingredients WHERE ingredient_id = NEW.id
        );
        RETURN NULL;
    END;
    $$
    """,
    """
    CREATE TRIGGER ingredients_touch_cocktails
    AFTER UPDATE OF is_alcoholic ON ingredients
    FOR EACH ROW
    WHEN (OLD.is_alcoholic IS DISTINCT FROM NEW.is_alcoholic)
    EXECUTE FUNCTION ingredients_touch_cocktails()
    """,
    # Backfill existing rows.
    "UPDATE cocktails SET is_alcoholic = is_alcoholic",
]

DOWNGRADE_SQL = [
    "DROP TRIGGER IF EXISTS ingredients_touch_cocktails ON ingredients",
    "DROP FUNCTION IF EXISTS ingredients_touch_cocktails()",
    "DROP TRIGGER IF EXISTS cocktail_ingredients_touch_cocktail ON cocktail_ingredients",
    "DROP FUNCTION IF EXISTS cocktail_ingredients_touch_cocktail()",
    "DROP TRIGGER IF EXISTS cocktails_compute_is_alcoholic ON cocktails",
    "DROP FUNCTION IF EXISTS cocktails_compute_is_alcoholic()",
]


def upgrade() -> None:
    """Upgrade schema."""
    for statement in UPGRADE_SQL:
        op.execute(statement)


def downgrade() -> None:
    """Downgrade schema."""
    for statement in DOWNGRADE_SQL:
        op.execute(statement)
