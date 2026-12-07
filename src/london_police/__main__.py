from __future__ import annotations

import argparse
import sys

from london_police.config import load_settings
from london_police.db import init_database
from london_police.importer import import_inbox
from london_police.report import publish_profile, write_report


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    parser = argparse.ArgumentParser(prog="london_police")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db")
    sub.add_parser("profile")
    sub.add_parser("import")
    report = sub.add_parser("report")
    report.add_argument("--month", required=True)
    args = parser.parse_args(argv)
    settings = load_settings()
    if args.command == "init-db":
        init_database(settings.database_url)
        print("Andmebaas on valmis.")
        return 0
    if args.command == "profile":
        publish_profile(settings)
        return 0
    if args.command == "import":
        code = import_inbox(settings)
        try:
            publish_profile(settings)
        except Exception as exc:
            print(f"Andmekvaliteedi märget ei uuendatud: {exc}")
        return code
    if args.command == "report":
        write_report(settings, args.month)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
