"""CSV contracts. Column names were checked against data/inbox on 2026-12-07."""

from __future__ import annotations

Column = tuple[str, str]

CRIME_COLUMNS: list[Column] = [
    ("Crime ID", "crime_id"),
    ("Month", "month"),
    ("Reported by", "reported_by"),
    ("Falls within", "falls_within"),
    ("Longitude", "longitude"),
    ("Latitude", "latitude"),
    ("Location", "location"),
    ("LSOA code", "lsoa_code"),
    ("LSOA name", "lsoa_name"),
    ("Crime type", "crime_type"),
    ("Last outcome category", "last_outcome_category"),
    ("Context", "context"),
]

OUTCOME_COLUMNS: list[Column] = [
    ("Crime ID", "crime_id"),
    ("Month", "month"),
    ("Reported by", "reported_by"),
    ("Falls within", "falls_within"),
    ("Longitude", "longitude"),
    ("Latitude", "latitude"),
    ("Location", "location"),
    ("LSOA code", "lsoa_code"),
    ("LSOA name", "lsoa_name"),
    ("Outcome type", "outcome_type"),
]

STOP_COLUMNS: list[Column] = [
    ("Type", "search_type"),
    ("Date", "occurred_at"),
    ("Part of a policing operation", "part_of_policing_operation"),
    ("Policing operation", "policing_operation"),
    ("Latitude", "latitude"),
    ("Longitude", "longitude"),
    ("Gender", "gender"),
    ("Age range", "age_range"),
    ("Self-defined ethnicity", "self_defined_ethnicity"),
    ("Officer-defined ethnicity", "officer_defined_ethnicity"),
    ("Legislation", "legislation"),
    ("Object of search", "object_of_search"),
    ("Outcome", "outcome"),
    ("Outcome linked to object of search", "outcome_linked_to_object_of_search"),
    ("Removal of more than just outer clothing", "removal_of_more_than_outer_clothing"),
]

CONTRACTS: dict[str, list[Column]] = {
    "crime": CRIME_COLUMNS,
    "outcome": OUTCOME_COLUMNS,
    "stop_search": STOP_COLUMNS,
}

# Explicit lists from the profile of the Kaggle extract. Updated after the scan
# if the published labels differ. Court disposals are intentionally absent:
# the question asks whether a charge was brought, and this extract contains
# a distinct "Suspect charged" outcome.
CHARGE_OUTCOMES: tuple[str, ...] = (
    "Suspect charged",
    "Suspect charged as part of another case",
)

ARREST_OUTCOMES: tuple[str, ...] = ("Suspect arrested",)

LANDING_TABLES = {
    "crime": "raw.crime_landing",
    "outcome": "raw.outcome_landing",
    "stop_search": "raw.stop_search_landing",
}

CORE_TABLES = {
    "crime": "core.crime",
    "outcome": "core.outcome",
    "stop_search": "core.stop_search",
}
