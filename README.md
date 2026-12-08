# Londoni politsei andmetoru

Python loeb kolm CSV-d, kontrollib kvaliteedi ja laadib need PostgreSQL-i. Ülesande punktide vastused on [docs/kodut66-lahendused.md](docs/kodut66-lahendused.md).

## Paigaldus

Vaja on Python 3.12 ja PostgreSQL 16 või uuemat.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
copy .env.example .env
```

Andmebaas, variant A (Docker):

```powershell
docker compose up -d
```

`.env.example` kasutab kasutajat `postgres`, parooli `postgres` ja andmebaasi `london_police` pordil 5432.

Variant B: kohalik PostgreSQL. Loo andmebaas `london_police` ja kirjuta selle ühendus `.env` faili võtmena `DATABASE_URL`.

```powershell
.\.venv\Scripts\python.exe -m london_police init-db
```

`init-db` käivitab [sql/01_schemas.sql](sql/01_schemas.sql), [sql/02_tables.sql](sql/02_tables.sql) ja [sql/03_marts.sql](sql/03_marts.sql).

## Käivitus

Pane CSV-d kausta `data/inbox`. Failinimi võib erineda; liik tuvastatakse päise järgi.

```powershell
.\.venv\Scripts\python.exe -m london_police import
.\.venv\Scripts\python.exe -m london_police report --month 2026-12
.\.venv\Scripts\python.exe -m london_police profile
.\.venv\Scripts\python.exe -m pytest
```

Õnnestunud fail liigub kausta `data/archive`. Vigane fail jääb inboxi. Sama käsk on ohutu uuesti käivitada: juba laaditud fail ja sama rida jäetakse vahele.

Kuine käivitus on [scripts/run_monthly_import.ps1](scripts/run_monthly_import.ps1). Windows Task Scheduleri näide, mida see projekt ise ei registreeri:

```text
schtasks /Create /TN "LondonPoliceImport" /SC MONTHLY /D 1 /ST 06:00 /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File <projekti-kaust>\scripts\run_monthly_import.ps1"
```

Analüüsivaated pärast laadimist:

```sql
SELECT month, borough, crime_type, crime_count FROM mart.crime_counts ORDER BY 1, 2, 3;
SELECT * FROM mart.crime_yoy ORDER BY 1, 2, 3;
SELECT * FROM mart.charge_rate;
SELECT * FROM mart.time_to_first_outcome;
SELECT * FROM mart.stop_search_arrest_rate ORDER BY 1;
```

Mida iga vaade vastab, on lahenduste faili punktis 5.
