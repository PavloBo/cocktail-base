"""CLI бэкенда: python -m app.cli make-admin <email>.

Первого администратора назначает тот, у кого есть доступ к серверу (SPEC §2);
дальше роли меняются в админке.
"""

import argparse
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import create_db_engine
from app.models import User


def make_admin(session: Session, email: str) -> bool:
    """Назначить роль admin; False — нет пользователя с таким email."""
    user = session.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None:
        return False
    user.role = "admin"
    session.commit()
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("make-admin", help="grant the admin role to a user")
    admin.add_argument("email")
    args = parser.parse_args(argv)

    engine = create_db_engine(get_settings())
    try:
        with Session(engine) as session:
            if not make_admin(session, args.email):
                print(f"No user with email {args.email!r}", file=sys.stderr)
                return 1
    finally:
        engine.dispose()
    print(f"{args.email} is now an admin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
