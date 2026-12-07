from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    database_url: str
    inbox: Path
    archive: Path
    reports: Path


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise SystemExit("DATABASE_URL puudub. Kopeeri .env.example failiks .env.")
    return Settings(
        database_url=database_url,
        inbox=ROOT / "data" / "inbox",
        archive=ROOT / "data" / "archive",
        reports=ROOT / "reports",
    )


def with_database(url: str, database: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, f"/{database}", parts.query, ""))


def database_name(url: str) -> str:
    name = urlsplit(url).path.lstrip("/")
    if not name:
        raise ValueError("Andmebaasi nimi puudub DATABASE_URL-ist.")
    return name
