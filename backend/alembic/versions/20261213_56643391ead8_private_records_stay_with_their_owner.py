"""Private records stay with their owner (stage 9)

A recipe may use public ingredients and its owner's private ones; bar, shopping
list, favorites and ratings may point at public records and the user's own.
Triggers reject anything else, whatever the write path.

cocktail_ingredients.ingredient_id becomes NO ACTION instead of RESTRICT: the
check runs at the end of the statement, so deleting a user cascades through
their recipes and ingredients in any order.

Revision ID: 56643391ead8
Revises: 3e6c257e745b
Create Date: 2026-12-13 14:50:03.646303

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "56643391ead8"
down_revision: str | Sequence[str] | None = "3e6c257e745b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


FK = "fk_cocktail_ingredients_ingredient_id_ingredients"

# (table, referenced table, column)
PERSONAL = [
    ("user_bar", "ingredients", "ingredient_id"),
    ("shopping_list_items", "ingredients", "ingredient_id"),
    ("favorites", "cocktails", "cocktail_id"),
    ("ratings_notes", "cocktails", "cocktail_id"),
]

UPGRADE_SQL = [
    """
    CREATE FUNCTION check_recipe_ingredient_owner() RETURNS trigger
    LANGUAGE plpgsql AS $$
    BEGIN
        IF EXISTS (
            SELECT 1
            FROM ingredients i, cocktails c
            WHERE i.id = NEW.ingredient_id
              AND c.id = NEW.cocktail_id
              AND i.owner_id IS NOT NULL
              AND i.owner_id IS DISTINCT FROM c.owner_id
        ) THEN
            RAISE EXCEPTION 'private ingredient % does not belong to the recipe owner',
                NEW.ingredient_id USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END $$
    """,
    """
    CREATE TRIGGER cocktail_ingredients_owner
    BEFORE INSERT OR UPDATE ON cocktail_ingredients
    FOR EACH ROW EXECUTE FUNCTION check_recipe_ingredient_owner()
    """,
    # TG_ARGV: referenced table, column with its id.
    """
    CREATE FUNCTION check_personal_record_owner() RETURNS trigger
    LANGUAGE plpgsql AS $$
    DECLARE
        record_owner integer;
    BEGIN
        EXECUTE format('SELECT owner_id FROM %I WHERE id = $1', TG_ARGV[0])
            INTO record_owner
            USING (to_jsonb(NEW) ->> TG_ARGV[1])::integer;
        IF record_owner IS NOT NULL AND record_owner <> NEW.user_id THEN
            RAISE EXCEPTION '% is a private record of another user', TG_ARGV[0]
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END $$
    """,
    *(
        f"""
        CREATE TRIGGER {table}_owner
        BEFORE INSERT OR UPDATE ON {table}
        FOR EACH ROW EXECUTE FUNCTION check_personal_record_owner('{target}', '{column}')
        """
        for table, target, column in PERSONAL
    ),
]

DOWNGRADE_SQL = [
    *(f"DROP TRIGGER {table}_owner ON {table}" for table, _, _ in PERSONAL),
    "DROP FUNCTION check_personal_record_owner()",
    "DROP TRIGGER cocktail_ingredients_owner ON cocktail_ingredients",
    "DROP FUNCTION check_recipe_ingredient_owner()",
]


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint(FK, "cocktail_ingredients", type_="foreignkey")
    op.create_foreign_key(FK, "cocktail_ingredients", "ingredients", ["ingredient_id"], ["id"])
    for statement in UPGRADE_SQL:
        op.execute(statement)


def downgrade() -> None:
    """Downgrade schema."""
    for statement in DOWNGRADE_SQL:
        op.execute(statement)
    op.drop_constraint(FK, "cocktail_ingredients", type_="foreignkey")
    op.create_foreign_key(
        FK, "cocktail_ingredients", "ingredients", ["ingredient_id"], ["id"], ondelete="RESTRICT"
    )
