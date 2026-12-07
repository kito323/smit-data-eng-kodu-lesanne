from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from london_police.config import ROOT, Settings
from london_police.db import connect
from london_police.quality import ISSUE_LABELS


MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def write_report(settings: Settings, month: str) -> Path:
    if not MONTH_RE.fullmatch(month):
        raise SystemExit("Kuu peab olema kujul YYYY-MM.")
    settings.reports.mkdir(parents=True, exist_ok=True)
    with connect(settings.database_url) as conn:
        files = conn.execute(
            """
            SELECT *
            FROM audit.v_import_monthly
            WHERE import_month = %s
            ORDER BY started_at, source_name NULLS FIRST
            """,
            (month,),
        ).fetchall()
        issues = conn.execute(
            """
            SELECT
                q.run_id,
                q.issue_code,
                q.severity,
                q.row_count,
                q.sample_value,
                f.source_name
            FROM audit.quality_issue AS q
            JOIN audit.import_run AS r ON r.run_id = q.run_id
            LEFT JOIN audit.import_file AS f ON f.file_id = q.file_id
            WHERE to_char(r.started_at, 'YYYY-MM') = %s
            ORDER BY q.run_id, f.source_name NULLS FIRST, q.issue_code
            """,
            (month,),
        ).fetchall()
    text = _render(month, files, issues)
    target = settings.reports / f"import-{month}.md"
    target.write_text(text, encoding="utf-8")
    print(text)
    print(f"Aruanne: {target}")
    return target


def _render(month: str, files: list[dict], issues: list[dict]) -> str:
    lines = [
        f"# Impordiaruanne {month}",
        "",
        "Aruanne koondab sellel kalendrikuul käivitatud impordid. Kuupäev on impordi käivitamise aeg, mitte kuriteo kuu.",
        "",
    ]
    if not files:
        lines.append("Sellel kuul importi ei käivitatud.")
        lines.append("")
        return "\n".join(lines)

    runs: dict[int, dict] = {}
    for row in files:
        run = runs.setdefault(
            row["run_id"],
            {
                "started_at": row["started_at"],
                "finished_at": row["finished_at"],
                "status": row["run_status"],
                "files": [],
            },
        )
        if row["file_id"] is not None:
            run["files"].append(row)

    issues_by_run: dict[int, list[dict]] = {}
    for issue in issues:
        issues_by_run.setdefault(issue["run_id"], []).append(issue)

    totals = {
        "read": 0,
        "loaded": 0,
        "rejected": 0,
        "skipped": 0,
    }
    for row in files:
        totals["read"] += row["rows_read"] or 0
        totals["loaded"] += row["rows_loaded"] or 0
        totals["rejected"] += row["rows_rejected"] or 0
        totals["skipped"] += row["rows_skipped_duplicate"] or 0

    lines.extend(
        [
            "## Kuu kokkuvõte",
            "",
            f"- Käivitusi: {len(runs)}",
            f"- Loetud ridu: {totals['read']}",
            f"- Laaditud ridu: {totals['loaded']}",
            f"- Tagasi lükatud ridu: {totals['rejected']}",
            f"- Duplikaadina vahele jäetud ridu: {totals['skipped']}",
            "",
        ]
    )
    for run_id, run in runs.items():
        lines.extend(_run_section(run_id, run, issues_by_run.get(run_id, [])))
    return "\n".join(lines)


def _run_section(run_id: int, run: dict, issues: list[dict]) -> list[str]:
    lines = [
        f"## Käivitus {run_id}",
        "",
        f"- Olek: {run['status']}",
        f"- Algus: {_stamp(run['started_at'])}",
        f"- Lõpp: {_stamp(run['finished_at'])}",
        "",
    ]
    if not run["files"]:
        lines.append("Uusi faile ei olnud.")
        lines.append("")
    else:
        lines.extend(
            [
                "| Fail | Andmestik | Olek | Loetud | Laaditud | Tagasi lükatud | Duplikaadid |",
                "| --- | --- | --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for row in run["files"]:
            lines.append(
                "| {name} | {dataset} | {status} | {read} | {loaded} | {rejected} | {skipped} |".format(
                    name=row["source_name"],
                    dataset=row["dataset"] or "",
                    status=row["file_status"],
                    read=row["rows_read"],
                    loaded=row["rows_loaded"],
                    rejected=row["rows_rejected"],
                    skipped=row["rows_skipped_duplicate"],
                )
            )
        lines.append("")
        errors = [row for row in run["files"] if row["error_message"]]
        if errors:
            lines.append("Vead:")
            lines.append("")
            for row in errors:
                lines.append(f"- {row['source_name']}: {row['error_message']}")
            lines.append("")
    if issues:
        lines.extend(
            [
                "| Probleem | Tase | Read | Fail |",
                "| --- | --- | ---: | --- |",
            ]
        )
        for issue in issues:
            label = ISSUE_LABELS.get(issue["issue_code"], issue["issue_code"])
            lines.append(
                f"| {label} | {issue['severity']} | {issue['row_count']} | {issue['source_name'] or 'kogu andmestik'} |"
            )
        lines.append("")
    return lines


def _stamp(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.astimezone().strftime("%Y-%m-%d %H:%M")


def publish_profile(settings: Settings) -> Path:
    """Write docs/andmekvaliteet.md from the database when it has rows, otherwise from inbox files."""
    from london_police.profile_data import build_profile_markdown

    target = ROOT / "docs" / "andmekvaliteet.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    with connect(settings.database_url) as conn:
        loaded = conn.execute("SELECT count(*) AS n FROM core.crime").fetchone()["n"]
        if loaded:
            text = build_profile_markdown(conn)
        else:
            text = build_profile_markdown(None, settings.inbox)
    target.write_text(text, encoding="utf-8")
    print(f"Andmekvaliteedi märge: {target}")
    return target
