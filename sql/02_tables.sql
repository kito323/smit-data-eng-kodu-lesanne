CREATE UNLOGGED TABLE IF NOT EXISTS raw.crime_landing (
    row_hash text NOT NULL,
    source_file text NOT NULL,
    crime_id text,
    month text,
    reported_by text,
    falls_within text,
    longitude text,
    latitude text,
    location text,
    lsoa_code text,
    lsoa_name text,
    crime_type text,
    last_outcome_category text,
    context text
);

CREATE UNLOGGED TABLE IF NOT EXISTS raw.outcome_landing (
    row_hash text NOT NULL,
    source_file text NOT NULL,
    crime_id text,
    month text,
    reported_by text,
    falls_within text,
    longitude text,
    latitude text,
    location text,
    lsoa_code text,
    lsoa_name text,
    outcome_type text
);

CREATE UNLOGGED TABLE IF NOT EXISTS raw.stop_search_landing (
    row_hash text NOT NULL,
    source_file text NOT NULL,
    search_type text,
    occurred_at text,
    part_of_policing_operation text,
    policing_operation text,
    latitude text,
    longitude text,
    gender text,
    age_range text,
    self_defined_ethnicity text,
    officer_defined_ethnicity text,
    legislation text,
    object_of_search text,
    outcome text,
    outcome_linked_to_object_of_search text,
    removal_of_more_than_outer_clothing text
);

CREATE TABLE IF NOT EXISTS core.crime (
    crime_pk bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    row_hash text NOT NULL UNIQUE,
    source_file text NOT NULL,
    crime_id text,
    month date NOT NULL,
    reported_by text,
    falls_within text,
    longitude double precision,
    latitude double precision,
    location text,
    lsoa_code text,
    lsoa_name text,
    crime_type text,
    last_outcome_category text,
    context text,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS core.outcome (
    outcome_pk bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    row_hash text NOT NULL UNIQUE,
    source_file text NOT NULL,
    crime_id text,
    month date NOT NULL,
    reported_by text,
    falls_within text,
    longitude double precision,
    latitude double precision,
    location text,
    lsoa_code text,
    lsoa_name text,
    outcome_type text,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS core.stop_search (
    stop_pk bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    row_hash text NOT NULL UNIQUE,
    source_file text NOT NULL,
    search_type text,
    occurred_at timestamptz NOT NULL,
    part_of_policing_operation text,
    policing_operation text,
    latitude double precision,
    longitude double precision,
    gender text,
    age_range text,
    self_defined_ethnicity text,
    officer_defined_ethnicity text,
    legislation text,
    object_of_search text,
    outcome text,
    outcome_linked_to_object_of_search text,
    removal_of_more_than_outer_clothing text,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit.import_run (
    run_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    status text NOT NULL CHECK (status IN ('running', 'success', 'failed', 'completed_with_warnings')),
    trigger text NOT NULL DEFAULT 'manual'
);

CREATE TABLE IF NOT EXISTS audit.import_file (
    file_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint NOT NULL REFERENCES audit.import_run (run_id) ON DELETE CASCADE,
    dataset text,
    source_name text NOT NULL,
    file_hash text,
    status text NOT NULL CHECK (status IN ('success', 'failed', 'skipped_duplicate')),
    rows_read bigint NOT NULL DEFAULT 0,
    rows_loaded bigint NOT NULL DEFAULT 0,
    rows_rejected bigint NOT NULL DEFAULT 0,
    rows_skipped_duplicate bigint NOT NULL DEFAULT 0,
    error_message text,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);

CREATE TABLE IF NOT EXISTS audit.quality_issue (
    issue_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint NOT NULL REFERENCES audit.import_run (run_id) ON DELETE CASCADE,
    file_id bigint REFERENCES audit.import_file (file_id) ON DELETE CASCADE,
    issue_code text NOT NULL,
    severity text NOT NULL CHECK (severity IN ('info', 'warning', 'error')),
    row_count bigint NOT NULL,
    sample_value text
);

CREATE INDEX IF NOT EXISTS crime_crime_id_idx ON core.crime (crime_id) WHERE crime_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS crime_month_type_idx ON core.crime (month, crime_type);
CREATE INDEX IF NOT EXISTS outcome_crime_month_idx ON core.outcome (crime_id, month);
CREATE INDEX IF NOT EXISTS stop_object_idx ON core.stop_search (object_of_search);
CREATE INDEX IF NOT EXISTS import_file_hash_idx ON audit.import_file (file_hash);

CREATE OR REPLACE VIEW audit.v_import_monthly AS
SELECT
    to_char(r.started_at, 'YYYY-MM') AS import_month,
    r.run_id,
    r.started_at,
    r.finished_at,
    r.status AS run_status,
    r.trigger,
    f.file_id,
    f.dataset,
    f.source_name,
    f.file_hash,
    f.status AS file_status,
    f.rows_read,
    f.rows_loaded,
    f.rows_rejected,
    f.rows_skipped_duplicate,
    f.error_message
FROM audit.import_run AS r
LEFT JOIN audit.import_file AS f ON f.run_id = r.run_id;
