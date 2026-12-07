from __future__ import annotations

from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from london_police.config import ROOT, database_name, with_database

SQL_FILES = ("01_schemas.sql", "02_tables.sql", "03_marts.sql")


def connect(url: str) -> psycopg.Connection:
    return psycopg.connect(url, row_factory=dict_row)


def ensure_database(url: str) -> None:
    name = database_name(url)
    admin_url = with_database(url, "postgres")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if exists is None:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


def apply_sql(url: str) -> None:
    sql_dir = ROOT / "sql"
    with connect(url) as conn:
        for name in SQL_FILES:
            script = (sql_dir / name).read_text(encoding="utf-8")
            conn.execute(script)
        conn.commit()


def init_database(url: str) -> None:
    ensure_database(url)
    apply_sql(url)


def file_sha256(path: Path) -> str:
    digest = hashlib_sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hashlib_sha256():
    import hashlib

    return hashlib.sha256()
