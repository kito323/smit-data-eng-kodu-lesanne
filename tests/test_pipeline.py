from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

import pytest

from london_police.config import Settings, load_settings, with_database
from london_police.contracts import ARREST_OUTCOMES, CHARGE_OUTCOMES, CONTRACTS
from london_police.db import connect, init_database
from london_police.importer import import_inbox
from london_police.quality import assess_row
from london_police.report import write_report

CRIME_HEADER = [name for name, _field in CONTRACTS["crime"]]
OUTCOME_HEADER = [name for name, _field in CONTRACTS["outcome"]]
STOP_HEADER = [name for name, _field in CONTRACTS["stop_search"]]


def _crime(**overrides: str) -> list[str]:
    values = {
        "crime_id": "abc",
        "month": "2015-01",
        "reported_by": "Metropolitan Police Service",
        "falls_within": "Metropolitan Police Service",
        "longitude": "-0.127",
        "latitude": "51.507",
        "location": "On or near High Street",
        "lsoa_code": "E01000001",
        "lsoa_name": "Westminster 001A",
        "crime_type": "Burglary",
        "last_outcome_category": "",
        "context": "",
    }
    values.update(overrides)
    return [values[name] for _header, name in CONTRACTS["crime"]]


def _stop(**overrides: str) -> list[str]:
    values = {
        "search_type": "Person search",
        "occurred_at": "2015-01-01T00:00:00+00:00",
        "part_of_policing_operation": "",
        "policing_operation": "",
        "latitude": "51.5",
        "longitude": "-0.1",
        "gender": "Male",
        "age_range": "18-24",
        "self_defined_ethnicity": "",
        "officer_defined_ethnicity": "",
        "legislation": "Police and Criminal Evidence Act 1984 (section 1)",
        "object_of_search": "Controlled drugs",
        "outcome": "Arrest",
        "outcome_linked_to_object_of_search": "",
        "removal_of_more_than_outer_clothing": "",
    }
    values.update(overrides)
    return [values[name] for _header, name in CONTRACTS["stop_search"]]


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


@pytest.fixture(scope="session")
def database_url() -> str:
    url = with_database(load_settings().database_url, "london_police_test")
    init_database(url)
    return url


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    inbox = tmp_path / "inbox"
    archive = tmp_path / "archive"
    reports = tmp_path / "reports"
    inbox.mkdir()
    archive.mkdir()
    return Settings(database_url, inbox, archive, reports)


@pytest.fixture
def fresh_db(database_url: str):
    with connect(database_url) as conn:
        conn.execute(
            """
            TRUNCATE
                audit.quality_issue,
                audit.import_file,
                audit.import_run,
                core.crime,
                core.outcome,
                core.stop_search,
                raw.crime_landing,
                raw.outcome_landing,
                raw.stop_search_landing
            RESTART IDENTITY CASCADE
            """
        )
        conn.commit()
    return database_url


def test_invalid_month_is_rejected_and_blank_id_is_kept():
    rejected = assess_row("crime", _crime(month="2015-13"))
    assert rejected.accepted is False
    assert rejected.reject_code == "invalid_month"

    kept = assess_row("crime", _crime(crime_id=""))
    assert kept.accepted is True
    assert "missing_crime_id" in [code for code, _sample in kept.soft]

    out_of_range = assess_row("crime", _crime(latitude="120", longitude="10"))
    assert out_of_range.accepted is True
    assert out_of_range.values["latitude"] == ""
    assert out_of_range.values["longitude"] == ""


def test_bad_stop_datetime_is_rejected():
    rejected = assess_row("stop_search", _stop(occurred_at="not-a-date"))
    assert rejected.accepted is False
    assert rejected.reject_code == "invalid_stop_datetime"
    assert assess_row("stop_search", _stop()).accepted is True


def test_predicates_are_explicit_in_sql():
    script = Path("sql/03_marts.sql").read_text(encoding="utf-8")
    for value in (*CHARGE_OUTCOMES, *ARREST_OUTCOMES):
        assert value in script


def test_bad_header_loads_nothing(settings: Settings, fresh_db: str):
    _write_csv(settings.inbox / "pytest-bad.csv", ["Foo", "Bar"], [["1", "2"]])
    assert import_inbox(settings, trigger="pytest") == 1
    with connect(fresh_db) as conn:
        assert conn.execute("SELECT count(*) AS n FROM core.crime").fetchone()["n"] == 0
        status = conn.execute(
            "SELECT status, error_message FROM audit.import_file WHERE source_name = 'pytest-bad.csv'"
        ).fetchone()
    assert status["status"] == "failed"
    assert (settings.inbox / "pytest-bad.csv").exists()


def test_row_rules_and_reimport(settings: Settings, fresh_db: str):
    rows = [
        _crime(crime_id="keep-1"),
        _crime(crime_id="", crime_type="Anti-social behaviour", lsoa_name="Camden 002B"),
        _crime(crime_id="bad-month", month="2015-13"),
    ]
    _write_csv(settings.inbox / "pytest-crime.csv", CRIME_HEADER, rows)
    assert import_inbox(settings, trigger="pytest") == 0
    with connect(fresh_db) as conn:
        loaded = conn.execute(
            "SELECT count(*) AS n, count(*) FILTER (WHERE crime_id IS NULL) AS blank FROM core.crime"
        ).fetchone()
        file_row = conn.execute(
            """
            SELECT rows_loaded, rows_rejected
            FROM audit.import_file
            WHERE source_name = 'pytest-crime.csv'
            """
        ).fetchone()
    assert loaded["n"] == 2
    assert loaded["blank"] == 1
    assert file_row["rows_loaded"] == 2
    assert file_row["rows_rejected"] == 1

    archived = settings.archive / "pytest-crime.csv"
    archived.replace(settings.inbox / "pytest-crime.csv")
    with connect(fresh_db) as conn:
        before = conn.execute("SELECT count(*) AS n FROM core.crime").fetchone()["n"]
    assert import_inbox(settings, trigger="pytest") == 0
    with connect(fresh_db) as conn:
        after = conn.execute("SELECT count(*) AS n FROM core.crime").fetchone()["n"]
        skipped = conn.execute(
            """
            SELECT status, rows_loaded
            FROM audit.import_file
            WHERE source_name = 'pytest-crime.csv'
            ORDER BY file_id DESC
            LIMIT 1
            """
        ).fetchone()
    assert before == after == 2
    assert skipped["status"] == "skipped_duplicate"
    assert skipped["rows_loaded"] == 0

    _write_csv(
        settings.inbox / "pytest-crime-extra.csv",
        CRIME_HEADER,
        rows[:2] + [_crime(crime_id="new-1", month="2015-02")],
    )
    assert import_inbox(settings, trigger="pytest") == 0
    with connect(fresh_db) as conn:
        total = conn.execute("SELECT count(*) AS n FROM core.crime").fetchone()["n"]
        extra = conn.execute(
            """
            SELECT rows_loaded, rows_skipped_duplicate
            FROM audit.import_file
            WHERE source_name = 'pytest-crime-extra.csv'
            """
        ).fetchone()
    assert total == 3
    assert extra["rows_loaded"] == 1
    assert extra["rows_skipped_duplicate"] == 2


def test_marts_answer_the_five_questions(fresh_db: str):
    charge = CHARGE_OUTCOMES[0]
    arrest = ARREST_OUTCOMES[0]
    with connect(fresh_db) as conn:
        crimes = [
            (1, "A", "2015-01-01", "Westminster 001A", "Burglary"),
            (2, "B", "2015-01-01", "Westminster 001A", "Burglary"),
            (3, "C", "2014-01-01", "Westminster 001A", "Burglary"),
            (4, None, "2015-01-01", "Camden 002B", "Anti-social behaviour"),
            (5, "D", "2015-06-01", "Camden 002B", "Theft"),
            (6, "E", "2015-01-01", "Somewhere Custom", "Robbery"),
        ]
        for number, crime_id, month, lsoa, crime_type in crimes:
            conn.execute(
                """
                INSERT INTO core.crime (row_hash, source_file, crime_id, month, lsoa_name, crime_type)
                VALUES (%s, 'pytest-mart', %s, %s, %s, %s)
                """,
                (f"{number:064d}", crime_id, month, lsoa, crime_type),
            )
        outcomes = [
            (11, "A", "2015-04-01", charge),
            (12, "A", "2015-03-01", "Under investigation"),
            (13, "B", "2015-01-01", "Investigation complete; no suspect identified"),
            (14, "D", "2015-01-01", charge),
            (15, "Z", "2015-02-01", charge),
        ]
        for number, crime_id, month, outcome_type in outcomes:
            conn.execute(
                """
                INSERT INTO core.outcome (row_hash, source_file, crime_id, month, outcome_type)
                VALUES (%s, 'pytest-mart', %s, %s, %s)
                """,
                (f"{number:064d}", crime_id, month, outcome_type),
            )
        stops = [
            (21, "Controlled drugs", arrest),
            (22, "Controlled drugs", "A no further action disposal"),
            (23, "Controlled drugs", None),
            (24, "Stolen goods", arrest),
            (25, None, arrest),
        ]
        for number, obj, outcome in stops:
            conn.execute(
                """
                INSERT INTO core.stop_search (row_hash, source_file, occurred_at, object_of_search, outcome)
                VALUES (%s, 'pytest-mart', %s, %s, %s)
                """,
                (f"{number:064d}", datetime(2015, 1, number - 20, tzinfo=timezone.utc), obj, outcome),
            )
        conn.commit()

        counts = {
            (row["month"].isoformat(), row["borough"], row["crime_type"]): row["crime_count"]
            for row in conn.execute("SELECT * FROM mart.crime_counts").fetchall()
        }
        assert counts[("2015-01-01", "Westminster", "Burglary")] == 2
        assert counts[("2014-01-01", "Westminster", "Burglary")] == 1
        assert counts[("2015-01-01", "Camden", "Anti-social behaviour")] == 1
        assert counts[("2015-01-01", "Somewhere Custom", "Robbery")] == 1

        yoy_2015 = conn.execute(
            """
            SELECT crime_count, prev_year_count, abs_change, pct_change
            FROM mart.crime_yoy
            WHERE month = '2015-01-01' AND borough = 'Westminster' AND crime_type = 'Burglary'
            """
        ).fetchone()
        yoy_2014 = conn.execute(
            """
            SELECT prev_year_count, abs_change, pct_change
            FROM mart.crime_yoy
            WHERE month = '2014-01-01' AND borough = 'Westminster' AND crime_type = 'Burglary'
            """
        ).fetchone()
        assert yoy_2015["crime_count"] == 2
        assert yoy_2015["prev_year_count"] == 1
        assert yoy_2015["abs_change"] == 1
        assert float(yoy_2015["pct_change"]) == pytest.approx(100)
        assert yoy_2014["prev_year_count"] is None
        assert yoy_2014["abs_change"] is None
        assert yoy_2014["pct_change"] is None

        charge_rate = conn.execute("SELECT * FROM mart.charge_rate").fetchone()
        assert charge_rate["crimes_with_id"] == 5
        assert charge_rate["crimes_charged"] == 2
        assert float(charge_rate["charge_rate"]) == pytest.approx(0.4)
        assert charge_rate["outcome_ids_not_in_street"] == 1

        timing = conn.execute("SELECT * FROM mart.time_to_first_outcome").fetchone()
        assert timing["crimes_in_average"] == 2
        assert float(timing["avg_months"]) == pytest.approx(1)
        assert timing["negative_duration_excluded"] == 1

        arrests = {
            row["object_of_search"]: row
            for row in conn.execute("SELECT * FROM mart.stop_search_arrest_rate").fetchall()
        }
        assert arrests["Controlled drugs"]["search_count"] == 3
        assert arrests["Controlled drugs"]["arrest_count"] == 1
        assert float(arrests["Controlled drugs"]["arrest_rate"]) == pytest.approx(1 / 3)
        assert arrests["Stolen goods"]["arrest_count"] == 1
        assert arrests["(puudub)"]["search_count"] == 1
        assert arrests["(puudub)"]["arrest_count"] == 1


def test_monthly_report_lists_the_run(settings: Settings, fresh_db: str):
    _write_csv(settings.inbox / "pytest-report.csv", CRIME_HEADER, [_crime(crime_id="report-1")])
    assert import_inbox(settings, trigger="pytest") == 0
    month = datetime.now().strftime("%Y-%m")
    target = write_report(settings, month)
    text = target.read_text(encoding="utf-8")
    assert "Laaditud ridu" in text
    assert "pytest-report.csv" in text
