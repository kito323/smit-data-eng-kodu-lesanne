from __future__ import annotations

import csv
import shutil
from dataclasses import dataclass
from pathlib import Path

from london_police.config import Settings
from london_police.contracts import CONTRACTS, LANDING_TABLES
from london_police.db import connect, file_sha256
from london_police.quality import (
    ISSUE_SEVERITY,
    FileRejected,
    IssueTally,
    assess_row,
    match_dataset,
)

csv.field_size_limit(10_000_000)

COPY_COLUMNS = {
    "crime": [
        "row_hash",
        "source_file",
        "crime_id",
        "month",
        "reported_by",
        "falls_within",
        "longitude",
        "latitude",
        "location",
        "lsoa_code",
        "lsoa_name",
        "crime_type",
        "last_outcome_category",
        "context",
    ],
    "outcome": [
        "row_hash",
        "source_file",
        "crime_id",
        "month",
        "reported_by",
        "falls_within",
        "longitude",
        "latitude",
        "location",
        "lsoa_code",
        "lsoa_name",
        "outcome_type",
    ],
    "stop_search": [
        "row_hash",
        "source_file",
        "search_type",
        "occurred_at",
        "part_of_policing_operation",
        "policing_operation",
        "latitude",
        "longitude",
        "gender",
        "age_range",
        "self_defined_ethnicity",
        "officer_defined_ethnicity",
        "legislation",
        "object_of_search",
        "outcome",
        "outcome_linked_to_object_of_search",
        "removal_of_more_than_outer_clothing",
    ],
}

PROMOTE_SQL = {
    "crime": """
        INSERT INTO core.crime (
            row_hash, source_file, crime_id, month, reported_by, falls_within,
            longitude, latitude, location, lsoa_code, lsoa_name, crime_type,
            last_outcome_category, context
        )
        SELECT DISTINCT ON (row_hash)
            row_hash,
            source_file,
            NULLIF(crime_id, ''),
            month::date,
            NULLIF(reported_by, ''),
            NULLIF(falls_within, ''),
            NULLIF(longitude, '')::double precision,
            NULLIF(latitude, '')::double precision,
            NULLIF(location, ''),
            NULLIF(lsoa_code, ''),
            NULLIF(lsoa_name, ''),
            NULLIF(crime_type, ''),
            NULLIF(last_outcome_category, ''),
            NULLIF(context, '')
        FROM raw.crime_landing
        ORDER BY row_hash
        ON CONFLICT (row_hash) DO NOTHING
    """,
    "outcome": """
        INSERT INTO core.outcome (
            row_hash, source_file, crime_id, month, reported_by, falls_within,
            longitude, latitude, location, lsoa_code, lsoa_name, outcome_type
        )
        SELECT DISTINCT ON (row_hash)
            row_hash,
            source_file,
            NULLIF(crime_id, ''),
            month::date,
            NULLIF(reported_by, ''),
            NULLIF(falls_within, ''),
            NULLIF(longitude, '')::double precision,
            NULLIF(latitude, '')::double precision,
            NULLIF(location, ''),
            NULLIF(lsoa_code, ''),
            NULLIF(lsoa_name, ''),
            NULLIF(outcome_type, '')
        FROM raw.outcome_landing
        ORDER BY row_hash
        ON CONFLICT (row_hash) DO NOTHING
    """,
    "stop_search": """
        INSERT INTO core.stop_search (
            row_hash, source_file, search_type, occurred_at,
            part_of_policing_operation, policing_operation, latitude, longitude,
            gender, age_range, self_defined_ethnicity, officer_defined_ethnicity,
            legislation, object_of_search, outcome, outcome_linked_to_object_of_search,
            removal_of_more_than_outer_clothing
        )
        SELECT DISTINCT ON (row_hash)
            row_hash,
            source_file,
            NULLIF(search_type, ''),
            occurred_at::timestamptz,
            NULLIF(part_of_policing_operation, ''),
            NULLIF(policing_operation, ''),
            NULLIF(latitude, '')::double precision,
            NULLIF(longitude, '')::double precision,
            NULLIF(gender, ''),
            NULLIF(age_range, ''),
            NULLIF(self_defined_ethnicity, ''),
            NULLIF(officer_defined_ethnicity, ''),
            NULLIF(legislation, ''),
            NULLIF(object_of_search, ''),
            NULLIF(outcome, ''),
            NULLIF(outcome_linked_to_object_of_search, ''),
            NULLIF(removal_of_more_than_outer_clothing, '')
        FROM raw.stop_search_landing
        ORDER BY row_hash
        ON CONFLICT (row_hash) DO NOTHING
    """,
}


@dataclass
class FileOutcome:
    name: str
    status: str
    dataset: str | None = None
    rows_read: int = 0
    rows_loaded: int = 0
    rows_rejected: int = 0
    rows_skipped_duplicate: int = 0
    warnings: int = 0
    error: str | None = None


def import_inbox(settings: Settings, trigger: str = "manual") -> int:
    settings.inbox.mkdir(parents=True, exist_ok=True)
    settings.archive.mkdir(parents=True, exist_ok=True)
    files = sorted(settings.inbox.glob("*.csv"))
    with connect(settings.database_url) as conn:
        with conn.transaction():
            run_id = conn.execute(
                """
                INSERT INTO audit.import_run (status, trigger)
                VALUES ('running', %s)
                RETURNING run_id
                """,
                (trigger,),
            ).fetchone()["run_id"]
        outcomes: list[FileOutcome] = []
        try:
            if not files:
                print("Uusi faile ei leitud.")
            for path in _ordered(files):
                outcomes.append(_process_file(conn, settings, run_id, path))
            dataset_warnings = _record_dataset_issues(conn, run_id)
            status = _run_status(outcomes, dataset_warnings)
            with conn.transaction():
                conn.execute(
                    """
                    UPDATE audit.import_run
                    SET status = %s, finished_at = now()
                    WHERE run_id = %s
                    """,
                    (status, run_id),
                )
                conn.execute("ANALYZE core.crime")
                conn.execute("ANALYZE core.outcome")
                conn.execute("ANALYZE core.stop_search")
        except Exception as exc:
            with conn.transaction():
                conn.execute(
                    """
                    UPDATE audit.import_run
                    SET status = 'failed', finished_at = now()
                    WHERE run_id = %s AND finished_at IS NULL
                    """,
                    (run_id,),
                )
            print(f"Import ebaõnnestus: {exc}")
            return 1
    for item in outcomes:
        print(
            f"{item.name}: {item.status} "
            f"loetud={item.rows_read} laaditud={item.rows_loaded} "
            f"tagasi={item.rows_rejected} duplikaadid={item.rows_skipped_duplicate}"
        )
    print(f"Import lõppes olekuga {status}.")
    return 0 if status != "failed" else 1


def _ordered(files: list[Path]) -> list[Path]:
    rank = {"crime": 0, "outcome": 1, "stop_search": 2}

    def sort_key(path: Path) -> tuple[int, str]:
        try:
            dataset = _header_dataset(path)
        except FileRejected:
            dataset = None
        return (rank.get(dataset or "", 9), path.name.lower())

    return sorted(files, key=sort_key)


def _header_dataset(path: Path) -> str:
    if path.stat().st_size == 0:
        raise FileRejected("Fail on tühi.")
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            header = next(csv.reader(handle), None)
    except UnicodeDecodeError as exc:
        raise FileRejected("Faili kodeering ei ole UTF-8.") from exc
    except csv.Error as exc:
        raise FileRejected("CSV ei ole loetav.") from exc
    if not header:
        raise FileRejected("Fail on tühi.")
    dataset = match_dataset(header)
    if dataset is None:
        raise FileRejected("Päis ei vasta lepingule.")
    return dataset


def _process_file(conn, settings: Settings, run_id: int, path: Path) -> FileOutcome:
    digest = file_sha256(path)
    with conn.transaction():
        seen = conn.execute(
            """
            SELECT 1
            FROM audit.import_file
            WHERE file_hash = %s AND status = 'success'
            LIMIT 1
            """,
            (digest,),
        ).fetchone()
    if seen:
        dataset = _dataset_or_none(path)
        _insert_file(
            conn,
            run_id,
            dataset,
            path.name,
            digest,
            "skipped_duplicate",
            error=None,
        )
        try:
            _move_to_archive(path, settings.archive, digest)
        except OSError as exc:
            print(f"{path.name}: arhiivi tõstmine ebaõnnestus: {exc}")
        return FileOutcome(path.name, "skipped_duplicate", dataset)

    try:
        dataset = _header_dataset(path)
        loaded = _load(conn, run_id, path, dataset, digest)
    except FileRejected as exc:
        _insert_file(conn, run_id, _dataset_or_none(path), path.name, digest, "failed", error=str(exc))
        return FileOutcome(path.name, "failed", error=str(exc))
    except Exception as exc:
        message = str(exc).strip() or exc.__class__.__name__
        _insert_file(conn, run_id, _dataset_or_none(path), path.name, digest, "failed", error=message[:2000])
        return FileOutcome(path.name, "failed", error=message[:2000])

    try:
        _move_to_archive(path, settings.archive, digest)
    except OSError as exc:
        print(f"{path.name}: arhiivi tõstmine ebaõnnestus: {exc}")
    return loaded


def _dataset_or_none(path: Path) -> str | None:
    try:
        return _header_dataset(path)
    except FileRejected:
        return None


def _load(conn, run_id: int, path: Path, dataset: str, digest: str) -> FileOutcome:
    columns = CONTRACTS[dataset]
    landing = LANDING_TABLES[dataset]
    copy_sql = f"COPY {landing} ({', '.join(COPY_COLUMNS[dataset])}) FROM STDIN"
    tallies: dict[str, IssueTally] = {}
    rows_read = 0
    header: list[str] = []

    def tally(code: str, sample: str | None) -> None:
        bucket = tallies.get(code)
        if bucket is None:
            bucket = IssueTally(ISSUE_SEVERITY[code])
            tallies[code] = bucket
        bucket.add(sample)

    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(f"TRUNCATE {landing}")
                with path.open("r", encoding="utf-8-sig", newline="") as handle:
                    reader = csv.reader(handle)
                    header = next(reader)
                    index = {name.strip(): pos for pos, name in enumerate(header)}
                    ordered = [index[column] for column, _name in columns]
                    with cur.copy(copy_sql) as copy:
                        for raw in reader:
                            rows_read += 1
                            if rows_read % 250_000 == 0:
                                print(f"{path.name}: loetud {rows_read} rida", flush=True)
                            if len(raw) == len(header):
                                fields = [raw[position] for position in ordered]
                            else:
                                fields = raw
                            assessment = assess_row(dataset, fields)
                            if not assessment.accepted:
                                sample = assessment.soft[0][1] if assessment.soft else None
                                tally(assessment.reject_code or "column_count", sample)
                                continue
                            for code, sample in assessment.soft:
                                tally(code, sample)
                            values = dict(assessment.values)
                            values["row_hash"] = assessment.row_hash
                            values["source_file"] = path.name
                            copy.write_row([values[column] for column in COPY_COLUMNS[dataset]])
                if rows_read == 0:
                    raise FileRejected("Failis ei ole andmeridu.")
                cur.execute(f"SELECT count(*) AS n FROM {landing}")
                landing_count = cur.fetchone()["n"]
                cur.execute(PROMOTE_SQL[dataset])
                inserted = cur.rowcount
                cur.execute(f"TRUNCATE {landing}")
                rejected = sum(
                    item.count for code, item in tallies.items() if ISSUE_SEVERITY[code] == "error"
                )
                warnings = sum(
                    item.count for code, item in tallies.items() if ISSUE_SEVERITY[code] == "warning"
                )
                cur.execute(
                    """
                    INSERT INTO audit.import_file (
                        run_id, dataset, source_name, file_hash, status,
                        rows_read, rows_loaded, rows_rejected, rows_skipped_duplicate,
                        finished_at
                    )
                    VALUES (%s, %s, %s, %s, 'success', %s, %s, %s, %s, now())
                    RETURNING file_id
                    """,
                    (
                        run_id,
                        dataset,
                        path.name,
                        digest,
                        rows_read,
                        inserted,
                        rejected,
                        landing_count - inserted,
                    ),
                )
                file_id = cur.fetchone()["file_id"]
                for code, item in tallies.items():
                    cur.execute(
                        """
                        INSERT INTO audit.quality_issue (
                            run_id, file_id, issue_code, severity, row_count, sample_value
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            run_id,
                            file_id,
                            code,
                            ISSUE_SEVERITY[code],
                            item.count,
                            " | ".join(item.samples) or None,
                        ),
                    )
    except FileRejected:
        raise
    except UnicodeDecodeError as exc:
        raise FileRejected("Faili kodeering ei ole UTF-8.") from exc

    rejected = sum(item.count for code, item in tallies.items() if ISSUE_SEVERITY[code] == "error")
    warnings = sum(item.count for code, item in tallies.items() if ISSUE_SEVERITY[code] == "warning")
    return FileOutcome(
        path.name,
        "success",
        dataset,
        rows_read,
        inserted,
        rejected,
        landing_count - inserted,
        warnings,
    )


def _insert_file(conn, run_id, dataset, name, digest, status, error) -> None:
    with conn.transaction():
        conn.execute(
            """
            INSERT INTO audit.import_file (
                run_id, dataset, source_name, file_hash, status, error_message, finished_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, now())
            """,
            (run_id, dataset, name, digest, status, error),
        )


def _record_dataset_issues(conn, run_id: int) -> int:
    warnings = 0
    with conn.transaction():
        negative = conn.execute(
            """
            SELECT count(*) AS n
            FROM (
                SELECT c.crime_id
                FROM core.crime AS c
                JOIN core.outcome AS o ON o.crime_id = c.crime_id
                WHERE NULLIF(btrim(c.crime_id), '') IS NOT NULL
                GROUP BY c.crime_id
                HAVING min(o.month) < min(c.month)
            ) AS earlier
            """
        ).fetchone()["n"]
        missing = conn.execute(
            """
            SELECT count(DISTINCT o.crime_id) AS n
            FROM core.outcome AS o
            WHERE NULLIF(btrim(o.crime_id), '') IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1 FROM core.crime AS c WHERE c.crime_id = o.crime_id
              )
            """
        ).fetchone()["n"]
        if negative:
            warnings += int(negative)
            conn.execute(
                """
                INSERT INTO audit.quality_issue (run_id, issue_code, severity, row_count)
                VALUES (%s, 'outcome_before_crime', 'warning', %s)
                """,
                (run_id, negative),
            )
        if missing:
            conn.execute(
                """
                INSERT INTO audit.quality_issue (run_id, issue_code, severity, row_count)
                VALUES (%s, 'outcome_without_crime', 'info', %s)
                """,
                (run_id, missing),
            )
    return warnings


def _run_status(outcomes: list[FileOutcome], dataset_warnings: int) -> str:
    if any(item.status == "failed" for item in outcomes):
        return "failed"
    if dataset_warnings or any(item.rows_rejected or item.warnings for item in outcomes):
        return "completed_with_warnings"
    return "success"


def _move_to_archive(path: Path, archive: Path, digest: str) -> None:
    archive.mkdir(parents=True, exist_ok=True)
    target = archive / path.name
    if target.exists():
        target = archive / f"{path.stem}-{digest[:8]}{path.suffix}"
    shutil.move(str(path), str(target))
