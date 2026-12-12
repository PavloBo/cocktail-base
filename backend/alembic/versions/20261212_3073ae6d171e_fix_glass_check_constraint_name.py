"""fix glass check constraint name

Revision 770450ed7892 passed an already-prefixed name to create_check_constraint,
so the naming convention prefixed it again: ck_cocktails_ck_cocktails_glass.

Revision ID: 3073ae6d171e
Revises: 770450ed7892
Create Date: 2026-12-12 19:30:33.748725

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3073ae6d171e"
down_revision: str | Sequence[str] | None = "770450ed7892"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


WRONG = "ck_cocktails_ck_cocktails_glass"
RIGHT = "ck_cocktails_glass"


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(f"ALTER TABLE cocktails RENAME CONSTRAINT {WRONG} TO {RIGHT}")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(f"ALTER TABLE cocktails RENAME CONSTRAINT {RIGHT} TO {WRONG}")
