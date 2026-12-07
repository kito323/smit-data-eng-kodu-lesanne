from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path

from london_police.contracts import ARREST_OUTCOMES, CHARGE_OUTCOMES, CONTRACTS
from london_police.quality import ISSUE_LABELS, match_dataset

LSOA_RE = re.compile(r"\s[0-9]{3}[A-Z]$")
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def build_profile_markdown(conn, inbox: Path | None = None) -> str:
    if conn is not None:
        return _from_database(conn)
    return _from_files(inbox or Path())


def _from_database(conn) -> str:
    crime = conn.execute(
        """
        SELECT
            count(*) AS rows,
            min(month) AS min_month,
            max(month) AS max_month,
            count(*) FILTER (WHERE crime_id IS NULL) AS empty_id,
            count(*) FILTER (WHERE latitude IS NULL OR longitude IS NULL) AS empty_coord,
            count(*) FILTER (WHERE crime_type IS NULL) AS empty_type,
            count(*) FILTER (WHERE NULLIF(btrim(lsoa_name), '') IS NOT NULL) AS lsoa_present,
            count(*) FILTER (WHERE btrim(lsoa_name) ~ '\\s[0-9]{3}[A-Z]$') AS lsoa_match
        FROM core.crime
        """
    ).fetchone()
    outcome = conn.execute(
        """
        SELECT
            count(*) AS rows,
            min(month) AS min_month,
            max(month) AS max_month,
            count(*) FILTER (WHERE crime_id IS NULL) AS empty_id,
            count(*) FILTER (WHERE outcome_type IS NULL) AS empty_type
        FROM core.outcome
        """
    ).fetchone()
    stop = conn.execute(
        """
        SELECT
            count(*) AS rows,
            min(occurred_at) AS min_at,
            max(occurred_at) AS max_at,
            count(*) FILTER (WHERE outcome IS NULL) AS empty_outcome,
            count(*) FILTER (WHERE object_of_search IS NULL) AS empty_object
        FROM core.stop_search
        """
    ).fetchone()
    outcome_types = conn.execute(
        """
        SELECT COALESCE(outcome_type, '(tühi)') AS label, count(*) AS n
        FROM core.outcome
        GROUP BY 1
        ORDER BY n DESC, label
        """
    ).fetchall()
    stop_outcomes = conn.execute(
        """
        SELECT COALESCE(outcome, '(tühi)') AS label, count(*) AS n
        FROM core.stop_search
        GROUP BY 1
        ORDER BY n DESC, label
        """
    ).fetchall()
    objects = conn.execute(
        """
        SELECT COALESCE(object_of_search, '(tühi)') AS label, count(*) AS n
        FROM core.stop_search
        GROUP BY 1
        ORDER BY n DESC, label
        """
    ).fetchall()
    latest = conn.execute(
        """
        SELECT max(f.run_id) AS run_id
        FROM audit.import_file AS f
        WHERE f.status = 'success' AND f.rows_loaded > 0
        """
    ).fetchone()["run_id"]
    issues = []
    files = []
    if latest is not None:
        issues = conn.execute(
            """
            SELECT issue_code, severity, sum(row_count) AS n
            FROM audit.quality_issue
            WHERE run_id = %s
            GROUP BY issue_code, severity
            ORDER BY n DESC
            """,
            (latest,),
        ).fetchall()
        files = conn.execute(
            """
            SELECT source_name, status, rows_read, rows_loaded, rows_rejected, rows_skipped_duplicate
            FROM audit.import_file
            WHERE run_id = %s
            ORDER BY source_name
            """,
            (latest,),
        ).fetchall()
    observed_charges = [
        row["label"]
        for row in outcome_types
        if re.search(r"\bcharg", row["label"], re.IGNORECASE)
    ]
    observed_arrests = [
        row["label"]
        for row in stop_outcomes
        if re.search(r"\barrest", row["label"], re.IGNORECASE)
    ]
    return _document(
        crime=crime,
        outcome=outcome,
        stop=stop,
        outcome_types=outcome_types,
        stop_outcomes=stop_outcomes,
        objects=objects,
        issues=issues,
        files=files,
        observed_charges=observed_charges,
        observed_arrests=observed_arrests,
        source="Andmebaasi laaditud read",
    )


def _from_files(inbox: Path) -> str:
    files = sorted(inbox.glob("*.csv")) if inbox.exists() else []
    if not files:
        return _rules() + "\n## Profiil\n\nInboxis ei ole CSV-faile. Arve ei ole mõõdetud.\n"
    counters = {
        name: {
            "rows": 0,
            "months": [],
            "empty": Counter(),
            "labels": Counter(),
            "lsoa_present": 0,
            "lsoa_match": 0,
        }
        for name in CONTRACTS
    }
    for path in files:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, None)
            if not header:
                continue
            dataset = match_dataset(header)
            if dataset is None:
                continue
            index = {cell.strip(): pos for pos, cell in enumerate(header)}
            columns = CONTRACTS[dataset]
            bucket = counters[dataset]
            for raw in reader:
                if len(raw) != len(header):
                    continue
                bucket["rows"] += 1
                values = {name: raw[index[column]].strip() for column, name in columns}
                for name, value in values.items():
                    if value == "":
                        bucket["empty"][name] += 1
                if dataset in {"crime", "outcome"} and MONTH_RE.fullmatch(values["month"]):
                    bucket["months"].append(values["month"])
                if dataset == "outcome" and values["outcome_type"]:
                    bucket["labels"][values["outcome_type"]] += 1
                if dataset == "stop_search":
                    if values["outcome"]:
                        bucket["labels"][("outcome", values["outcome"])] += 1
                    if values["object_of_search"]:
                        bucket["labels"][("object", values["object_of_search"])] += 1
                if dataset == "crime" and values["lsoa_name"]:
                    bucket["lsoa_present"] += 1
                    if LSOA_RE.search(values["lsoa_name"]):
                        bucket["lsoa_match"] += 1
    # File scan is a fallback before the database load. The submitted document
    # is refreshed from the database after import, where the figures below are replaced.
    lines = [_rules(), "", "## Profiil failidest", ""]
    for dataset, bucket in counters.items():
        months = bucket["months"]
        span = f"{min(months)} kuni {max(months)}" if months else "puudub"
        lines.append(f"- {dataset}: {bucket['rows']} rida, kuu {span}")
    lines.append("")
    return "\n".join(lines)


def _document(
    crime,
    outcome,
    stop,
    outcome_types,
    stop_outcomes,
    objects,
    issues,
    files,
    observed_charges,
    observed_arrests,
    source,
) -> str:
    lines = [
        _rules(),
        "",
        f"## Profiil",
        "",
        f"Allikas: {source}.",
        "",
        "### Mahud",
        "",
        f"- Kuriteod: {crime['rows']} rida, { _span(crime['min_month'], crime['max_month']) }",
        f"- Menetlustulemused: {outcome['rows']} rida, { _span(outcome['min_month'], outcome['max_month']) }",
        f"- Läbiotsimised: {stop['rows']} rida, { _span(stop['min_at'], stop['max_at']) }",
        f"- Tühi kuriteo ID tänavafailis: {crime['empty_id']} ({_pct(crime['empty_id'], crime['rows'])})",
        f"- Puuduv koordinaat tänavafailis: {crime['empty_coord']} ({_pct(crime['empty_coord'], crime['rows'])})",
        f"- Tühi kuriteoliik: {crime['empty_type']}",
        f"- LSOA nimi sobib linnaosa mustriga: {crime['lsoa_match']} / {crime['lsoa_present']}",
        f"- Tühi kuriteo ID menetlustulemustes: {outcome['empty_id']}",
        f"- Tühi menetlustulemuse liik: {outcome['empty_type']}",
        f"- Tühi läbiotsimise tulemus: {stop['empty_outcome']}",
        f"- Tühi läbiotsimise eesmärk: {stop['empty_object']}",
        "",
        "### Menetlustulemuse liigid",
        "",
        *_counts(outcome_types),
        "",
        "### Läbiotsimise tulemused",
        "",
        *_counts(stop_outcomes),
        "",
        "### Läbiotsimise eesmärgid",
        "",
        *_counts(objects),
        "",
        "### Süüdistus ja vahistamine",
        "",
        "Süüdistuseks loetakse ainult need menetlustulemused, mille tekst ütleb, et süüdistus esitati. "
        "Kohtu hilisemad tulemused (vangistus, trahv, tingimisi karistus) ei ole süüdistuse esitamine ja jäävad määrast välja, "
        "sest selles väljavõttes on süüdistusel oma liik.",
        "",
        f"- Kasutatud süüdistuse liigid: {', '.join(CHARGE_OUTCOMES)}",
        f"- Väljavõttes sõnaga charge: {', '.join(observed_charges) or 'puudub'}",
        f"- Kasutatud vahistamise tulemused: {', '.join(ARREST_OUTCOMES)}",
        f"- Väljavõttes sõnaga arrest: {', '.join(observed_arrests) or 'puudub'}",
        "",
    ]
    if files:
        lines.extend(["### Viimane import", ""])
        for row in files:
            lines.append(
                f"- {row['source_name']}: {row['status']}, loetud {row['rows_read']}, "
                f"laaditud {row['rows_loaded']}, tagasi {row['rows_rejected']}, "
                f"duplikaadid {row['rows_skipped_duplicate']}"
            )
        lines.append("")
    if issues:
        lines.extend(
            [
                "### Kvaliteediloendurid viimases laadimises",
                "",
                "Loendur käib kõigi loetud ridade kohta enne duplikaatide eemaldamist ja liidab failid kokku. Tabeli mahud ülal on alles jäänud read.",
                "",
            ]
        )
        for issue in issues:
            label = ISSUE_LABELS.get(issue["issue_code"], issue["issue_code"])
            lines.append(f"- {label} ({issue['severity']}): {issue['n']}")
        lines.append("")
    return "\n".join(lines)


def _counts(rows) -> list[str]:
    if not rows:
        return ["- väärtusi ei ole"]
    return [f"- {row['label']}: {row['n']}" for row in rows]


def _span(start, end) -> str:
    if start is None or end is None:
        return "vahemik puudub"
    return f"{start} kuni {end}"


def _pct(part, whole) -> str:
    if not whole:
        return "0%"
    return f"{(100 * part / whole):.1f}%"


def _rules() -> str:
    return """# Andmekvaliteet

Kontroll on kahel tasandil. Vale fail ei jõua andmebaasi. Vigane üksikrida kas jäetakse välja või laaditakse koos loenduriga, sõltuvalt sellest, kas viga rikub rea tähenduse.

## Fail

Fail lükatakse tagasi, kui see on tühi, ei ole UTF-8, päis ei vasta lepingule või selles ei ole ühtegi andmerida. Katkine CSV (sulgemata jutumärk) katkestab kogu faili, sest järgmisi ridu ei saa usaldusväärselt eraldada. Tagasilükatud fail jääb kausta `data/inbox`, et seda saaks parandatult uuesti proovida. Sama sisu (SHA-256) teist korda ei laadita.

## Rida

Rida jääb välja ainult siis, kui kuu ei ole `YYYY-MM`, läbiotsimise aeg ei ole loetav, rida on tühi või veergude arv ei klapi. Need read ei ole ajateljele ega sündmusele asetatavad.

Ülejäänud probleemid jäävad reale külge ja loendatakse:

- Tühi kuriteo identifikaator on allika reegel, mitte viga. Antisocial behaviour ja osa muid kirjeid avaldatakse ilma ID-ta. Kuritegude arv hoiab rea alles. Süüdistuse määr ja menetluse aeg kasutavad ainult identifikaatoriga kuritegusid, nagu küsimus küsib.
- Puuduv või poolik koordinaat jääb tühjaks. Kuritegu ise on endiselt kehtiv, asukoht on anonümiseerimise või puuduva punkti tõttu tühi.
- Vahemikust väljas koordinaat tühjendatakse, et katkine arv ei moonutaks hilisemat kaardistust.
- Tühi kuriteoliik, menetlustulemus või läbiotsimise eesmärk jääb reale ja läheb aruandes eraldi ämbrisse `(puudub)`.

Sama loogiline rida jäetakse `row_hash` tõttu vahele. Tühikud rea otstes lõigatakse enne räsi. Nii ei loe kuine kordus ega allikas korduv rida kuritegu kaks korda.

Linnaosa loetakse LSOA nimest, mille lõpus on kood kujul `018A`. Kui muster ei sobi, jääb alles terve nimi.
"""
