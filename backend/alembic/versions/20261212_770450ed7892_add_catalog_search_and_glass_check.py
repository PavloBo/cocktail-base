"""add catalog search and glass check

Revision ID: 770450ed7892
Revises: e67f5697fe14
Create Date: 2026-12-12 19:07:45.976686

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "770450ed7892"
down_revision: str | Sequence[str] | None = "e67f5697fe14"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


GLASSES = (
    "rocks",
    "highball",
    "collins",
    "coupe",
    "martini",
    "margarita",
    "hurricane",
    "wine",
    "flute",
    "shot",
    "mug",
    "copper-mug",
    "tiki",
    "pint",
    "other",
)
GLASS_CHECK = "glass IS NULL OR glass IN ({})".format(", ".join(f"'{g}'" for g in GLASSES))

SEARCH_TABLES = ("cocktail_translations", "ingredient_translations")


def upgrade() -> None:
    """Upgrade schema."""
    # Normalisation used by catalog search: case-insensitive, and "ё" matches "е".
    op.execute(
        """
        CREATE FUNCTION search_normalize(value text) RETURNS text
        LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
        RETURN translate(lower(value), 'ё', 'е')
        """
    )
    for table in SEARCH_TABLES:
        op.drop_index(f"ix_{table}_name_trgm", table_name=table)
        op.execute(
            f"CREATE INDEX ix_{table}_name_search ON {table} "
            "USING gin (search_normalize(name) gin_trgm_ops)"
        )

    # Glass becomes a closed list (names are translated in app.core.reference_names).
    op.execute(
        "UPDATE cocktails SET glass = 'other' WHERE glass IS NOT NULL AND NOT (" + GLASS_CHECK + ")"
    )
    op.create_check_constraint("ck_cocktails_glass", "cocktails", GLASS_CHECK)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("ck_cocktails_glass", "cocktails", type_="check")
    for table in SEARCH_TABLES:
        op.drop_index(f"ix_{table}_name_search", table_name=table)
        op.execute(f"CREATE INDEX ix_{table}_name_trgm ON {table} USING gin (name gin_trgm_ops)")
    op.execute("DROP FUNCTION search_normalize(text)")
