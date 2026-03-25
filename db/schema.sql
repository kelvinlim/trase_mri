-- trase_mri normalized schema
-- Designed from MRI_masterlist_v1.1.xlsx workbook analysis

PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS studies (
    study_id   TEXT PRIMARY KEY,  -- VS, GRF, HCS20, CRF
    study_name TEXT
);

CREATE TABLE IF NOT EXISTS subjects (
    subject_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    study_id     TEXT NOT NULL REFERENCES studies(study_id),
    subject_code TEXT NOT NULL,
    has_mri      INTEGER,          -- 0/1 flag
    cohort_code  TEXT,              -- HCS20_code or GRF_code from cohort sheets
    UNIQUE(study_id, subject_code)
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id         INTEGER NOT NULL REFERENCES subjects(subject_id),
    visit_id           TEXT,       -- original unique_visit_ID
    visit_number       TEXT,
    scan_date          DATE,
    protocol           TEXT,       -- MRI_Scanning_protocol (1901, 2105, 2202, 2206)
    scanner            TEXT,
    session_number     INTEGER,
    global_session_key TEXT UNIQUE
);

CREATE TABLE IF NOT EXISTS scans (
    scan_id                INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id             INTEGER NOT NULL REFERENCES sessions(session_id),
    modality               TEXT,    -- Structural, fMRI, DTI, MRS, etc.
    sequence               TEXT,    -- e.g. T1 MPRAGE, T2 FLAIR, etc.
    mri_number             TEXT,
    raw_data_folder        TEXT,
    raw_data_file_name     TEXT,
    preprocessed_available INTEGER,  -- 0/1 flag, currently all null
    quality                TEXT,     -- nullable, for future QC pipeline output
    notes                  TEXT
);

CREATE TABLE IF NOT EXISTS clinical_assessments (
    assessment_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id                INTEGER NOT NULL REFERENCES sessions(session_id),
    dx                        TEXT,    -- diagnosis
    psychosis_yn              TEXT,
    fep_yn                    TEXT,    -- first episode psychosis
    fep_date                  DATE,
    tresp_yn                  TEXT,    -- treatment resistant
    trs_yn                    TEXT,
    clozapine_initiation_date DATE,
    ultra_yn                  TEXT,    -- ultra treatment resistant
    ultra_date                DATE
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id       INTEGER NOT NULL REFERENCES sessions(session_id),
    pipeline_name    TEXT NOT NULL,
    pipeline_version TEXT,
    status           TEXT NOT NULL DEFAULT 'PENDING',
    created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at       DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_subjects_study ON subjects(study_id);
CREATE INDEX IF NOT EXISTS idx_subjects_code ON subjects(subject_code);
CREATE INDEX IF NOT EXISTS idx_sessions_subject ON sessions(subject_id);
CREATE INDEX IF NOT EXISTS idx_sessions_date ON sessions(scan_date);
CREATE INDEX IF NOT EXISTS idx_scans_session ON scans(session_id);
CREATE INDEX IF NOT EXISTS idx_scans_modality ON scans(modality);
CREATE INDEX IF NOT EXISTS idx_clinical_session ON clinical_assessments(session_id);
CREATE INDEX IF NOT EXISTS idx_pipeline_session ON pipeline_runs(session_id);
CREATE INDEX IF NOT EXISTS idx_pipeline_status ON pipeline_runs(status);
