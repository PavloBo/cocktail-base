"""Index personal data by cocktail and ingredient (CASCADE deletes, stage 8 review)

Revision ID: c3fdd4a34bf0
Revises: 496f24f16ef5
Create Date: 2026-12-13 14:02:29.430184

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3fdd4a34bf0"
down_revision: str | Sequence[str] | None = "496f24f16ef5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(op.f("ix_favorites_cocktail_id"), "favorites", ["cocktail_id"], unique=False)
    op.create_index(
        op.f("ix_ratings_notes_cocktail_id"), "ratings_notes", ["cocktail_id"], unique=False
    )
    op.create_index(
        op.f("ix_shopping_list_items_ingredient_id"),
        "shopping_list_items",
        ["ingredient_id"],
        unique=False,
    )
    op.create_index(op.f("ix_user_bar_ingredient_id"), "user_bar", ["ingredient_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_user_bar_ingredient_id"), table_name="user_bar")
    op.drop_index(op.f("ix_shopping_list_items_ingredient_id"), table_name="shopping_list_items")
    op.drop_index(op.f("ix_ratings_notes_cocktail_id"), table_name="ratings_notes")
    op.drop_index(op.f("ix_favorites_cocktail_id"), table_name="favorites")
