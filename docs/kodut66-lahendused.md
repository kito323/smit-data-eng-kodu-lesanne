# Kodutöö lahendused

Ülesanded on samas järjekorras kui lähteülesandes. Paigaldus ja käivitamine on [README.md](../README.md).

## 1. Andmebaasi loomine ja andmete import

Andmestruktuur on kolmes SQL-skriptis. `python -m london_police init-db` käivitab need järjekorras.

- [sql/01_schemas.sql](../sql/01_schemas.sql) loob skeemid `raw`, `core`, `audit` ja `mart`.
- [sql/02_tables.sql](../sql/02_tables.sql) loob tabelid, võtmed ja indeksid.
- [sql/03_marts.sql](../sql/03_marts.sql) loob analüüsivaated.

`raw` on laadimise ajutine maandumine, kõik väljad tekstina. `core` on püsivad tüübitud tabelid: `crime`, `outcome`, `stop_search`. Igal real on `bigint` primaarvõti ja unikaalne `row_hash`. `crime_id` ei ole primaarvõti, sest osal kuritegudel identifikaator puudub ja ühel kuriteol on mitu menetlustulemust. Kuu on kuu esimene päev, koordinaadid on `double precision`.

Import on `src/london_police/importer.py`. CSV loetakse voona, korras read lähevad `COPY`-ga maandumistabelisse ja sealt ühe transaktsioonina `core` tabelisse.

## 2. Andmekvaliteet

Kontroll on faili ja rea tasandil, kood on `src/london_police/quality.py`. Mõõdetud mahud ja valikute põhjendus on [docs/andmekvaliteet.md](andmekvaliteet.md).

Vale päis, tühi fail, vale kodeering või katkine CSV ei jõua andmebaasi ja fail jääb kausta `data/inbox`. Rida jääb välja ainult siis, kui kuu või läbiotsimise aeg ei ole loetav, rida on tühi või veergude arv ei klapi. Tühi kuriteo identifikaator, puuduv koordinaat ja tühi läbiotsimise eesmärk jäävad alles ja loendatakse skeemis `audit`.

Selles väljavõttes jäi tänavafailist vahele 350 012 sama rida, menetlustulemustest 154 644 ja läbiotsimistest 11 765. Tagasi ei lükatud ühtegi rida.

## 3. Automaatne andmeimport

`python -m london_police import` vaatab kausta `data/inbox`. Faili SHA-256, mis on juba olekus `success`, jäetakse vahele. Uue faili sees juba nähtud read jätab vahele `row_hash`. Ebaõnnestunud faili räsi ei blokeeri uut katset.

Sama käsk on kuine töö: [scripts/run_monthly_import.ps1](../scripts/run_monthly_import.ps1). Projekti ennast ajastatud ülesandeks ei registreerita. Uus kuu on uus CSV inboxis. Toru ei laadi ise data.police.uk arhiivi.

Teine käivitus samade kolme failiga laadis 0 rida ja `core.crime` jäi 2 596 467 reale.

## 4. Impordi aruandlus

Iga käivitus kirjutab `audit.import_run`, `audit.import_file` ja `audit.quality_issue` tabelitesse mahu, vahelejätmised, kvaliteediloendurid ja vea. Kuuaruanne on `python -m london_police report --month YYYY-MM`. See loeb impordi kalendrikuud, mitte kuriteo kuud, ja kirjutab faili `reports/import-YYYY-MM.md`.

Selle laadimise aruanne on [reports/import-2026-12.md](../reports/import-2026-12.md).

## 5. Andmeletid

Vaated on [sql/03_marts.sql](../sql/03_marts.sql). Linnaosa on LSOA nimi ilma lõpukoodita (`Westminster 018A`). Kõigil nimetatud LSOA nimedel see muster sobis.

- `mart.crime_counts` loeb kuriteod kuu, linnaosa ja kuriteoliigi kaupa. Tulemus on 20 144 rühma ja 2 596 467 kuritegu.
- `mart.crime_yoy` võrdleb sama lõiget eelmise aasta sama kuuga. `pct_change` on protsent. Esimesel aastal on võrdlus tühi. Võrdlus on olemas 11 806 rühmal.
- `mart.charge_rate` jagab identifikaatoriga kuriteod, millel on menetlustulemus `Suspect charged` või `Suspect charged as part of another case`, kõigi identifikaatoriga kuritegude arvuga. Tulemus on 222 593 / 2 141 607 = 10,39%. Vangistus, trahv ja muu kohtu tulemus ei ole süüdistuse esitamine.
- `mart.time_to_first_outcome` on keskmine kuude arv tänavafaili kuust sama identifikaatori esimese menetlustulemuse kuuni. Keskmine on 1,20 kuud. 832 negatiivset vahet on keskmisest väljas, sest allikas on kuu täpsusega.
- `mart.stop_search_arrest_rate` on tulemuse `Suspect arrested` osakaal läbiotsimise eesmärgi kaupa. Tühi eesmärk on ämbris `(puudub)` ja tühi tulemus jääb nimetajasse. Controlled drugs 16,7%, articles for use in criminal damage 25,1%.

## 6. Dokumentatsioon

Paigaldus ja käivitus on [README.md](../README.md). Andmestruktuur ja ülesannete vastused on selles failis. Kvaliteedireeglid ja mõõdetud probleemid on [docs/andmekvaliteet.md](andmekvaliteet.md).

Tehnilised valikud: PostgreSQL ja Python, laadimine `COPY`-ga, korduvkäivitus faili ja rea räsiga, üks käsk ilma eraldi töövoomootorita. Skeemid hoiavad maandumise, püsivad read, auditi ja analüüsi lahus.

Piirangud: kuu täpsus, anonümiseeritud koordinaadid, tühi kuriteo identifikaator, menetlustulemused ilma tänavarea kuriteota (24 032 identifikaatorit) ja staatiline inbox. Uus süüdistuse või vahistamise silt ei lähe nimekirja automaatselt.

## 7. Tehisintellekt

Lahenduse kavandas ja kirjutas Cursori agent mudeliga Grok 4.7. Esmalt teostati plaani koostamine (Plan mode) kodutöö algkirjelduse põhjal ning sellele teostati mõningaid manuaalseid täpsustusi enne kui AI Agent mode kasutades seda plaani realiseerima lasti. Tulemuste vormistamiste jooksul tehti ka veel lisaks mõningaid muudatusi, kuid seda siis juba peamiselt jällegi agendiga.
