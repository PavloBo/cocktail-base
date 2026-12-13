"""CLI бэкенда.

- `make-admin <email>` — первого администратора назначает тот, у кого есть доступ
  к серверу (SPEC §2); дальше роли меняются в админке.
- `translate [--locale ru|uk] [--entity …] [--limit N] [--max-characters N] [--dry-run]`
  — машинные черновики RU/UK через DeepL для записей без перевода (этап 11).
- `translation-report` — доля переведённых и проверенных записей по языкам.
- `analytics-rollup` — ночная задача статистики (этап 12): свернуть прошедшие дни в
  агрегаты, удалить сырые события старше 180 дней и старые соли, пересчитать
  просмотры коктейлей за 30 дней.
"""

import argparse
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import create_db_engine
from app.models import User
from app.services.admin_jobs import import_locked
from app.services.analytics import rollup
from app.translation.deepl import DeepLTranslator, TranslationError
from app.translation.drafts import (
    DEFAULT_ENTITIES,
    DRAFT_LOCALES,
    ENTITIES,
    coverage,
    draft_translations,
    format_coverage,
)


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
    translate = commands.add_parser(
        "translate", help="machine-translate missing RU/UK content with DeepL (drafts)"
    )
    translate.add_argument("--locale", action="append", choices=DRAFT_LOCALES)
    translate.add_argument(
        "--entity",
        action="append",
        choices=ENTITIES,
        help="default: cocktail and ingredient; category and tag drafts are final at once",
    )
    translate.add_argument("--limit", type=positive_int, help="records per entity and locale")
    translate.add_argument(
        "--max-characters", type=positive_int, help="stop before sending more text"
    )
    translate.add_argument("--dry-run", action="store_true", help="only count, send nothing")
    commands.add_parser("translation-report", help="share of translated records by locale")
    commands.add_parser(
        "analytics-rollup", help="nightly: aggregate past days, purge old events, update views"
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    engine = create_db_engine(settings)
    try:
        with Session(engine) as session:
            if args.command == "make-admin":
                if not make_admin(session, args.email):
                    print(f"No user with email {args.email!r}", file=sys.stderr)
                    return 1
                print(f"{args.email} is now an admin")
            elif args.command == "translate":
                return run_translate(session, settings.deepl_api_key.get_secret_value(), args)
            elif args.command == "analytics-rollup":
                print(rollup(session).summary())
            else:
                print(format_coverage(coverage(session)))
    finally:
        engine.dispose()
    return 0


def positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number <= 0:
        raise argparse.ArgumentTypeError(f"expected a positive integer, got {value!r}")
    return number


def run_translate(session: Session, api_key: str, args: argparse.Namespace) -> int:
    translator = None
    if not args.dry_run:
        # Пока идёт импорт, контент не меняется (как и правки в админке, этап 10).
        if import_locked(session):
            print("An import is running; try again when it finishes.", file=sys.stderr)
            return 1
        try:
            translator = DeepLTranslator(api_key)
        except TranslationError as error:
            print(f"{error}: set DEEPL_API_KEY in .env", file=sys.stderr)
            return 1
    try:
        report = draft_translations(
            session,
            translator,
            locales=args.locale or DRAFT_LOCALES,
            entities=args.entity or DEFAULT_ENTITIES,
            limit=args.limit,
            max_characters=args.max_characters,
            dry_run=args.dry_run,
        )
    finally:
        if translator is not None:
            translator.close()
    print(report.summary())
    print()
    print(format_coverage(coverage(session)))
    # Упёрлись в заданный лимит символов — это не ошибка; квота и сбои DeepL — ошибка.
    return 1 if report.stopped_by in ("quota", "error") else 0


if __name__ == "__main__":
    sys.exit(main())
