"""Import exclusions (stage 10)

Cocktails deleted in the admin panel are remembered by external_id, so the
next TheCocktailDB import does not bring them back.

Revision ID: e300021f11f1
Revises: 56643391ead8
Create Date: 2026-12-13 16:41:49.847099

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e300021f11f1"
down_revision: str | Sequence[str] | None = "56643391ead8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "import_exclusions",
        sa.Column("external_id", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("external_id", name=op.f("pk_import_exclusions")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("import_exclusions")
