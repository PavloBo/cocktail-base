"""add unit check

cocktail_ingredients.unit becomes a closed list (app.core.constants.UNITS).

Revision ID: b42ff087303e
Revises: 3073ae6d171e
Create Date: 2026-12-12 20:10:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b42ff087303e"
down_revision: str | Sequence[str] | None = "3073ae6d171e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen copy of UNITS at the time of this migration.
UNITS = (
    "ml",
    "g",
    "tsp",
    "tbsp",
    "dash",
    "drop",
    "splash",
    "pinch",
    "part",
    "piece",
    "slice",
    "wedge",
    "twist",
    "peel",
    "cube",
    "sprig",
    "leaf",
    "scoop",
    "top",
)
UNIT_CHECK = "unit IS NULL OR unit IN ({})".format(", ".join(f"'{u}'" for u in UNITS))


def upgrade() -> None:
    """Upgrade schema."""
    # Units outside the list cannot be converted reliably: keep the original text and
    # drop the number too, otherwise it would show up without a unit. SET expressions
    # see the old row, so amount_text is built before amount is cleared.
    op.execute(
        "UPDATE cocktail_ingredients "
        "SET amount_text = COALESCE(amount_text, trim(concat(amount::text, ' ', unit))), "
        f"amount = NULL, unit = NULL WHERE NOT ({UNIT_CHECK})"
    )
    # Short name: the naming convention adds the "ck_cocktail_ingredients_" prefix.
    op.create_check_constraint("unit", "cocktail_ingredients", UNIT_CHECK)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_cocktail_ingredients_unit"), "cocktail_ingredients", type_="check")
