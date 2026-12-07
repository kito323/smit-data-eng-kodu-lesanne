from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from london_police.contracts import CONTRACTS

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")

ISSUE_SEVERITY = {
    "missing_crime_id": "info",
    "missing_coordinates": "info",
    "partial_coordinates": "warning",
    "invalid_coordinates": "warning",
    "coordinates_out_of_range": "warning",
    "missing_crime_type": "warning",
    "missing_outcome_type": "warning",
    "missing_object_of_search": "warning",
    "invalid_month": "error",
    "invalid_stop_datetime": "error",
    "empty_row": "error",
    "column_count": "error",
    "outcome_before_crime": "warning",
    "outcome_without_crime": "info",
}

ISSUE_LABELS = {
    "missing_crime_id": "Tühi kuriteo identifikaator",
    "missing_coordinates": "Puuduvad koordinaadid",
    "partial_coordinates": "Ainult üks koordinaat",
    "invalid_coordinates": "Koordinaat ei ole arv",
    "coordinates_out_of_range": "Koordinaat väljaspool lubatud vahemikku",
    "missing_crime_type": "Tühi kuriteoliik",
    "missing_outcome_type": "Tühi menetlustulemus",
    "missing_object_of_search": "Tühi läbiotsimise eesmärk",
    "invalid_month": "Kuu ei ole kujul YYYY-MM",
    "invalid_stop_datetime": "Läbiotsimise aeg ei ole loetav",
    "empty_row": "Tühi rida",
    "column_count": "Vale veergude arv",
    "outcome_before_crime": "Menetlustulemus on varasem kui kuriteo kuu",
    "outcome_without_crime": "Menetlustulemuse identifikaatorit ei ole tänavafailis",
}


class FileRejected(Exception):
    pass


@dataclass
class IssueTally:
    severity: str
    count: int = 0
    samples: list[str] = field(default_factory=list)

    def add(self, sample: str | None = None) -> None:
        self.count += 1
        if sample and len(self.samples) < 5:
            self.samples.append(sample[:200])


@dataclass
class RowAssessment:
    accepted: bool
    reject_code: str | None
    soft: list[tuple[str, str | None]]
    values: dict[str, str]
    row_hash: str | None


def header_names(dataset: str) -> list[str]:
    return [header for header, _name in CONTRACTS[dataset]]


def inspect_header(header: list[str]) -> str:
    dataset = match_dataset(header)
    if dataset is None:
        raise FileRejected("Päis ei vasta lepingule.")
    return dataset


def match_dataset(header: list[str]) -> str | None:
    names = [cell.strip() for cell in header]
    if len(names) != len(set(names)):
        return None
    got = set(names)
    for dataset, columns in CONTRACTS.items():
        expected = [column for column, _name in columns]
        if got == set(expected) and len(names) == len(expected):
            return dataset
    return None


def ordered_fields(dataset: str, header: list[str], row: list[str]) -> list[str]:
    index = {name.strip(): position for position, name in enumerate(header)}
    if len(row) != len(header):
        return row
    return [row[index[column]].strip() if row[index[column]] is not None else "" for column, _name in CONTRACTS[dataset]]


def row_hash(dataset: str, values: list[str]) -> str:
    payload = dataset + "\x1e" + "\x1f".join(values)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_month(value: str) -> date | None:
    if not MONTH_RE.fullmatch(value):
        return None
    year, month = value.split("-")
    return date(int(year), int(month), 1)


def parse_stop_datetime(value: str) -> datetime | None:
    if not value:
        return None
    candidate = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        parsed = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                parsed = datetime.strptime(value, fmt)
                break
            except ValueError:
                continue
        if parsed is None:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _coordinates(latitude: str, longitude: str) -> tuple[str, str, list[str]]:
    if latitude == "" and longitude == "":
        return "", "", ["missing_coordinates"]
    if latitude == "" or longitude == "":
        return "", "", ["partial_coordinates"]
    try:
        lat = float(latitude)
        lon = float(longitude)
    except ValueError:
        return "", "", ["invalid_coordinates"]
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return "", "", ["coordinates_out_of_range"]
    return latitude, longitude, []


def _reject(code: str, values: list[str]) -> RowAssessment:
    sample = ", ".join(values)[:200]
    return RowAssessment(False, code, [(code, sample)], {}, None)


def assess_row(dataset: str, fields: list[str]) -> RowAssessment:
    columns = CONTRACTS[dataset]
    if len(fields) != len(columns):
        return _reject("column_count", fields)
    cleaned = [field.strip() for field in fields]
    if all(value == "" for value in cleaned):
        return _reject("empty_row", cleaned)

    mapped = {name: cleaned[index] for index, (_header, name) in enumerate(columns)}
    soft: list[tuple[str, str | None]] = []

    if dataset in {"crime", "outcome"}:
        month = parse_month(mapped["month"])
        if month is None:
            return _reject("invalid_month", cleaned)
        mapped["month"] = month.isoformat()
        if mapped["crime_id"] == "":
            soft.append(("missing_crime_id", None))
        lat, lon, coord_issues = _coordinates(mapped["latitude"], mapped["longitude"])
        mapped["latitude"] = lat
        mapped["longitude"] = lon
        soft.extend((code, mapped["latitude"] or mapped["longitude"] or None) for code in coord_issues)
        if dataset == "crime" and mapped["crime_type"] == "":
            soft.append(("missing_crime_type", None))
        if dataset == "outcome" and mapped["outcome_type"] == "":
            soft.append(("missing_outcome_type", None))
    else:
        occurred = parse_stop_datetime(mapped["occurred_at"])
        if occurred is None:
            return _reject("invalid_stop_datetime", cleaned)
        mapped["occurred_at"] = occurred.isoformat()
        lat, lon, coord_issues = _coordinates(mapped["latitude"], mapped["longitude"])
        mapped["latitude"] = lat
        mapped["longitude"] = lon
        soft.extend((code, None) for code in coord_issues)
        if mapped["object_of_search"] == "":
            soft.append(("missing_object_of_search", None))

    return RowAssessment(True, None, soft, mapped, row_hash(dataset, cleaned))
