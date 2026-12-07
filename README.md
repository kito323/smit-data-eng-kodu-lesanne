# Londoni politsei andmetoru

Python loeb kolm data.police.uk CSV-d (tänavakuriteod, menetlustulemused, läbiotsimised), kontrollib kvaliteedi ja laadib need PostgreSQL-i. SQL-vaated vastavad viiele analüüsiküsimusele. Sama käsk on ohutu uuesti käivitada: juba laaditud fail ja sama rida jäetakse vahele.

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

## Käivitus

Pane CSV-d kausta `data/inbox`. Failinimi võib erineda; liik tuvastatakse päise järgi. Oodatud veerud on data.police.uk tänava-, tulemuse- ja läbiotsimisfaili veerud.

```powershell
.\.venv\Scripts\python.exe -m london_police import
.\.venv\Scripts\python.exe -m london_police report --month 2026-12
.\.venv\Scripts\python.exe -m pytest
```

Õnnestunud fail liigub kausta `data/archive`. Vigane fail jääb inboxi. `import` võib kuu aega hiljem uuesti käia: uus fail laaditakse, vana räsi jäetakse vahele.

Kuine käivitus on `scripts/run_monthly_import.ps1`. Windows Task Scheduleri näide, mida see projekt ise ei registreeri:

```text
schtasks /Create /TN "LondonPoliceImport" /SC MONTHLY /D 1 /ST 06:00 /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File <projekti-kaust>\scripts\run_monthly_import.ps1"
```

## Andmeletid

```sql
SELECT month, borough, crime_type, crime_count FROM mart.crime_counts ORDER BY 1, 2, 3;
SELECT * FROM mart.crime_yoy ORDER BY 1, 2, 3;
SELECT * FROM mart.charge_rate;
SELECT * FROM mart.time_to_first_outcome;
SELECT * FROM mart.stop_search_arrest_rate ORDER BY 1;
```

- `crime_counts` loeb registreeritud kuriteod kuu, linnaosa ja kuriteoliigi kaupa. Linnaosa on LSOA nimi ilma lõpukoodita (`Westminster 018A`).
- `crime_yoy` võrdleb sama linnaosa ja kuriteoliigi arvu eelmise aasta sama kuuga. `pct_change` on protsent. Esimesel aastal on võrdlus tühi.
- `charge_rate` on identifikaatoriga kuritegude osakaal, millel on menetlustulemus `Suspect charged` või `Suspect charged as part of another case`.
- `time_to_first_outcome` on keskmine kuude arv registreerimisest esimese menetlustulemuseni. Negatiivne vahe on keskmisest väljas.
- `stop_search_arrest_rate` on vahistamise osakaal läbiotsimise eesmärgi kaupa. Vahistamine on tulemus `Suspect arrested`. Tühi tulemus jääb nimetajasse.

## Tehnilised valikud

Andmed liiguvad voona ja `COPY`-ga, mitte reakaupa `INSERT`-iga. Iga fail on üks transaktsioon. Korduvkäivitus toetub faili SHA-256-le ja rea SHA-256-le. Kvaliteediprobleemid ja vead jäävad skeemi `audit`. Kuuaruanne loeb sealt impordi kalendrikuu, mitte kuriteo kuu.

Eraldi töövoomootorit ei ole. Üks käsk ja üks kuukiri on selle mahu jaoks läbipaistvam.

Skeemid: `raw` on ajutine maandumine, `core` on tüübitud read, `audit` on jooksud, `mart` on vaated. `crime_id` ei ole primaarvõti, sest tühi identifikaator on lubatud ja ühel kuriteol on mitu menetlustulemust.

## Piirangud

Allikas on kuu täpsusega, koordinaadid on anonümiseeritud ja osa kuritegusid on ilma identifikaatorita. Menetlustulemus võib viidata kuriteole, mida tänavafailis ei ole; need jäävad süüdistuse määrast ja ajaarvestusest välja. Kohtu hilisemad tulemused (vangistus, trahv) ei lähe süüdistuse hulka, sest süüdistusel on oma liik. Uus tulemuse silt ei lähe automaatselt süüdistuse ega vahistamise alla. Toru ei laadi ise data.police.uk arhiivi: uus kuu on uus CSV inboxis.

## Andmekvaliteet

Reeglid, mõõdetud mahud ja valikute põhjendus on failis [docs/andmekvaliteet.md](docs/andmekvaliteet.md). `python -m london_police profile` kirjutab selle uuesti.

## Tehisintellekt

Lahenduse kavandas ja kirjutas Cursori agent mudeliga Grok 4.7. Inimene peaks üle vaatama andmebaasi skeemi, süüdistuse ja vahistamise nimekirja ning selle, kas README väited kattuvad `docs/andmekvaliteet.md` arvudega.
