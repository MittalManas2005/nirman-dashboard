"""Command line entry points: `python -m app.cli <command>`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import BACKEND_DIR, REPO_DIR


def migrate() -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")


def seed_reference() -> None:
    from .db import SessionLocal
    from .seed import seed_reference as _seed

    db = SessionLocal()
    try:
        _seed(db)
    finally:
        db.close()


def load_demo(out_dir: str, limit_files: list[str] | None = None) -> None:
    """Load synthetic portal files through the real pipeline (spreadsheet mode)."""
    from .db import SessionLocal
    from .ingest.loader import load_directory

    db = SessionLocal()
    try:
        load_directory(db, Path(out_dir), only=limit_files)
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    sub.add_parser("seed-reference")
    d = sub.add_parser("load-demo")
    d.add_argument("--dir", default=str(REPO_DIR / "datagen" / "out"))
    d.add_argument("--only", nargs="*", default=None, help="file names to load (default: all portal files)")
    sub.add_parser("refresh-suggestions")
    args = p.parse_args(argv)

    if args.cmd == "migrate":
        migrate()
    elif args.cmd == "seed-reference":
        seed_reference()
    elif args.cmd == "load-demo":
        load_demo(args.dir, args.only)
    elif args.cmd == "refresh-suggestions":
        from .db import SessionLocal
        from .eligibility.engine import refresh_suggestions

        db = SessionLocal()
        try:
            print(refresh_suggestions(db))
        finally:
            db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
