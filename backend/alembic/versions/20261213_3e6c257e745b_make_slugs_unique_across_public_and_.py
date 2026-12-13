"""Make slugs unique across public and private records (full review after stage 8)

Private slugs carry a "--" part, public ones never do: a slug addresses at most
one record, and imported or admin-created public slugs cannot hit a private one.

Revision ID: 3e6c257e745b
Revises: c3fdd4a34bf0
Create Date: 2026-12-13 14:22:37.233825

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3e6c257e745b"
down_revision: str | Sequence[str] | None = "c3fdd4a34bf0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


TABLES = ("ingredients", "cocktails")


def upgrade() -> None:
    """Upgrade schema."""
    for table in TABLES:
        op.drop_index(f"uq_{table}_owner_slug", table_name=table)
        op.drop_index(f"uq_{table}_slug_public", table_name=table)
        op.create_index(f"uq_{table}_slug", table, ["slug"], unique=True)
        op.create_check_constraint(
            "slug_namespace", table, "(owner_id IS NULL) = (strpos(slug, '--') = 0)"
        )


def downgrade() -> None:
    """Downgrade schema."""
    for table in TABLES:
        op.drop_constraint(op.f(f"ck_{table}_slug_namespace"), table, type_="check")
        op.drop_index(f"uq_{table}_slug", table_name=table)
        op.create_index(
            f"uq_{table}_slug_public",
            table,
            ["slug"],
            unique=True,
            postgresql_where="owner_id IS NULL",
        )
        op.create_index(
            f"uq_{table}_owner_slug",
            table,
            ["owner_id", "slug"],
            unique=True,
            postgresql_where="owner_id IS NOT NULL",
        )
