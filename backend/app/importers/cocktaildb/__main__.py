"""CLI: python -m app.importers.cocktaildb [--cache-dir DIR] [--offline] [--dry-run]."""

import argparse
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.importers.cocktaildb.importer import import_cocktaildb
from app.importers.cocktaildb.source import CocktailDBClient

DEFAULT_CACHE = Path(__file__).resolve().parents[3] / ".cache" / "cocktaildb"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Import cocktails from TheCocktailDB.")
    parser.add_argument(
        "--cache-dir", type=Path, default=DEFAULT_CACHE, help=f"default: {DEFAULT_CACHE}"
    )
    parser.add_argument("--offline", action="store_true", help="use only cached responses")
    parser.add_argument("--dry-run", action="store_true", help="roll back instead of commit")
    args = parser.parse_args(argv)

    client = CocktailDBClient(args.cache_dir, offline=args.offline)
    engine = create_engine(get_settings().database_url)
    try:
        with Session(engine) as session:
            report = import_cocktaildb(session, client)
            if args.dry_run:
                session.rollback()
            else:
                session.commit()
    finally:
        engine.dispose()
    print(report.summary())
    print(f"HTTP requests: {client.requests}" + (" (dry run, rolled back)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
