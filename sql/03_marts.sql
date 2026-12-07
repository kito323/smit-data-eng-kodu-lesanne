-- Linnaosa tuleb LSOA nimest: "Westminster 018A" -> "Westminster".
-- Kui muster ei sobi, jääb alles terve nimi, et rida ei kaoks aruandest.

CREATE OR REPLACE VIEW mart.crime_counts AS
SELECT
    c.month,
    CASE
        WHEN btrim(c.lsoa_name) ~ '\s[0-9]{3}[A-Z]$'
            THEN btrim(regexp_replace(btrim(c.lsoa_name), '\s[0-9]{3}[A-Z]$', ''))
        WHEN NULLIF(btrim(c.lsoa_name), '') IS NULL THEN '(puudub)'
        ELSE btrim(c.lsoa_name)
    END AS borough,
    COALESCE(NULLIF(btrim(c.crime_type), ''), '(puudub)') AS crime_type,
    count(*) AS crime_count
FROM core.crime AS c
GROUP BY 1, 2, 3;

-- Eelmise aasta sama kuu. Esimesel aastal on võrdlus tühi, mitte null.
CREATE OR REPLACE VIEW mart.crime_yoy AS
SELECT
    current_month.month,
    current_month.borough,
    current_month.crime_type,
    current_month.crime_count,
    previous_month.crime_count AS prev_year_count,
    CASE
        WHEN previous_month.crime_count IS NULL THEN NULL
        ELSE current_month.crime_count - previous_month.crime_count
    END AS abs_change,
    CASE
        WHEN previous_month.crime_count IS NULL OR previous_month.crime_count = 0 THEN NULL
        ELSE (current_month.crime_count - previous_month.crime_count)::numeric * 100
            / previous_month.crime_count
    END AS pct_change
FROM mart.crime_counts AS current_month
LEFT JOIN mart.crime_counts AS previous_month
    ON previous_month.borough = current_month.borough
    AND previous_month.crime_type = current_month.crime_type
    AND previous_month.month = (current_month.month - INTERVAL '1 year')::date;

-- Süüdistus on eraldi menetlustulemus, mitte hilisem kohtuotsus.
-- Nimekiri on selle väljavõtte "Outcome type" väärtustest.
CREATE OR REPLACE VIEW mart.charge_rate AS
WITH crimes AS (
    SELECT DISTINCT crime_id
    FROM core.crime
    WHERE NULLIF(btrim(crime_id), '') IS NOT NULL
),
charged AS (
    SELECT DISTINCT o.crime_id
    FROM core.outcome AS o
    JOIN crimes AS c ON c.crime_id = o.crime_id
    WHERE o.outcome_type IN (
        'Suspect charged',
        'Suspect charged as part of another case'
    )
)
SELECT
    (SELECT count(*) FROM crimes) AS crimes_with_id,
    (SELECT count(*) FROM charged) AS crimes_charged,
    CASE
        WHEN (SELECT count(*) FROM crimes) = 0 THEN NULL
        ELSE (SELECT count(*) FROM charged)::numeric / (SELECT count(*) FROM crimes)
    END AS charge_rate,
    (
        SELECT count(DISTINCT o.crime_id)
        FROM core.outcome AS o
        WHERE NULLIF(btrim(o.crime_id), '') IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM core.crime AS c WHERE c.crime_id = o.crime_id
          )
    ) AS outcome_ids_not_in_street;

-- Kuu täpsus: allikas ei avalda päeva. Negatiivne vahe jääb keskmisest välja.
CREATE OR REPLACE VIEW mart.time_to_first_outcome AS
WITH bounds AS (
    SELECT
        c.crime_id,
        min(c.month) AS crime_month,
        min(o.month) AS first_outcome_month
    FROM core.crime AS c
    JOIN core.outcome AS o ON o.crime_id = c.crime_id
    WHERE NULLIF(btrim(c.crime_id), '') IS NOT NULL
    GROUP BY c.crime_id
),
diffs AS (
    SELECT
        (
            EXTRACT(YEAR FROM first_outcome_month) * 12
            + EXTRACT(MONTH FROM first_outcome_month)
            - EXTRACT(YEAR FROM crime_month) * 12
            - EXTRACT(MONTH FROM crime_month)
        )::int AS months_to_outcome
    FROM bounds
)
SELECT
    count(*) FILTER (WHERE months_to_outcome >= 0) AS crimes_in_average,
    avg(months_to_outcome) FILTER (WHERE months_to_outcome >= 0) AS avg_months,
    count(*) FILTER (WHERE months_to_outcome < 0) AS negative_duration_excluded
FROM diffs;

-- Vahistamine on läbiotsimise Outcome täpne väärtus. Tühi tulemus jääb nimetajasse.
CREATE OR REPLACE VIEW mart.stop_search_arrest_rate AS
SELECT
    COALESCE(NULLIF(btrim(object_of_search), ''), '(puudub)') AS object_of_search,
    count(*) AS search_count,
    count(*) FILTER (
        WHERE outcome IN ('Suspect arrested')
    ) AS arrest_count,
    count(*) FILTER (
        WHERE outcome IN ('Suspect arrested')
    )::numeric / count(*) AS arrest_rate
FROM core.stop_search
GROUP BY 1;
