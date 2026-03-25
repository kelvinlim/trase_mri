"""
Ingest MRI_masterlist_v1.1.xlsx into a normalized SQLite database.

Usage:
    python db/ingest.py                           # default paths
    python db/ingest.py --excel path.xlsx --db path.db
"""

import argparse
import os
import sqlite3
import pandas as pd
import numpy as np

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_EXCEL = os.path.join(ROOT_DIR, "MRI_masterlist_v1.1.xlsx")
DEFAULT_DB = os.path.join(ROOT_DIR, "db", "trase_mri.db")
SCHEMA_FILE = os.path.join(ROOT_DIR, "db", "schema.sql")

# Excel error tokens to convert to NaN
ERROR_TOKENS = ["#NAME?", "#REF!", "#ERROR!", "#VALUE!", "#DIV/0!", "#N/A"]

# Protocol → study mapping from Project_modality sheet
PROTOCOL_STUDY_MAP = {
    1901: "VS",
    2105: "GRF",
    2202: "HCS20",
    2206: "CRF",
}

STUDY_NAMES = {
    "VS": "VS",
    "GRF": "GRF",
    "HCS20": "HCS20",
    "CRF": "CRF",
}


def load_and_clean(excel_path, sheet_name):
    """Load an Excel sheet and replace error tokens with NaN."""
    try:
        df = pd.read_excel(excel_path, sheet_name=sheet_name)
    except Exception as e:
        print(f"  Warning: could not load sheet '{sheet_name}': {e}")
        return pd.DataFrame()
    df.replace(ERROR_TOKENS, np.nan, inplace=True)
    # Fix known typos in source data
    if "Modality" in df.columns:
        df["Modality"] = df["Modality"].replace({"Structrual": "Structural"})
    return df


def normalize_str(series):
    """Normalize a string column: strip, remove trailing .0, convert blanks to NaN."""
    s = series.astype(str).str.strip().replace(["nan", "None", ""], np.nan)
    s = s.str.replace(r"\.0$", "", regex=True)
    return s


def create_database(db_path):
    """Create the database and apply the schema."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    if os.path.exists(db_path):
        os.remove(db_path)
        print(f"Removed existing database: {db_path}")

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys=ON")
    with open(SCHEMA_FILE) as f:
        conn.executescript(f.read())
    print(f"Created database with schema: {db_path}")
    return conn


def ingest_studies(conn):
    """Insert the known studies."""
    for study_id, study_name in STUDY_NAMES.items():
        conn.execute(
            "INSERT INTO studies (study_id, study_name) VALUES (?, ?)",
            (study_id, study_name),
        )
    conn.commit()
    print(f"  Inserted {len(STUDY_NAMES)} studies")


def ingest_subjects(conn, session_log, cohort_20yr, cohort_grf):
    """
    Build the subjects table from unique (study, subject_code) pairs
    found in session_log, enriched with cohort codes.
    """
    # Build subject → study mapping from session_log
    subjects_df = (
        session_log[["Subject_code", "study_id"]]
        .dropna(subset=["Subject_code", "study_id"])
        .drop_duplicates()
    )

    # Build cohort lookup: subject_code → cohort_code
    cohort_map = {}
    if not cohort_20yr.empty and "Subject_code" in cohort_20yr.columns:
        c20 = cohort_20yr[["Subject_code"]].copy()
        c20["Subject_code"] = normalize_str(c20["Subject_code"])
        if "HCS20_code" in cohort_20yr.columns:
            c20["cohort_code"] = normalize_str(cohort_20yr["HCS20_code"])
            for _, row in c20.dropna(subset=["Subject_code", "cohort_code"]).iterrows():
                cohort_map[row["Subject_code"]] = row["cohort_code"]

    if not cohort_grf.empty and "Subject_code" in cohort_grf.columns:
        cg = cohort_grf[["Subject_code"]].copy()
        cg["Subject_code"] = normalize_str(cg["Subject_code"])
        if "GRF_code" in cohort_grf.columns:
            cg["cohort_code"] = normalize_str(cohort_grf["GRF_code"])
            for _, row in cg.dropna(subset=["Subject_code", "cohort_code"]).iterrows():
                cohort_map[row["Subject_code"]] = row["cohort_code"]

    inserted = 0
    subject_pk_map = {}  # (study_id, subject_code) → subject_id
    for _, row in subjects_df.iterrows():
        study_id = row["study_id"]
        subject_code = row["Subject_code"]
        cohort_code = cohort_map.get(subject_code)

        cursor = conn.execute(
            "INSERT INTO subjects (study_id, subject_code, has_mri, cohort_code) VALUES (?, ?, 1, ?)",
            (study_id, subject_code, cohort_code),
        )
        subject_pk_map[(study_id, subject_code)] = cursor.lastrowid
        inserted += 1

    conn.commit()
    print(f"  Inserted {inserted} subjects")
    return subject_pk_map


def ingest_sessions_and_scans(conn, session_log, subject_pk_map):
    """
    Insert sessions and scans from the session_log.
    Session_log is at scan/sequence granularity, so we group by session first.
    """
    # Build a session identifier from (study_id, Subject_code, visit_id)
    sl = session_log.copy()

    # Determine visit_id: prefer unique_visit_ID, fall back to Visit_no.
    if "unique_visit_ID" in sl.columns:
        sl["_visit_id"] = sl["unique_visit_ID"]
    else:
        sl["_visit_id"] = np.nan

    if "Visit_no." in sl.columns:
        visit_no = normalize_str(sl["Visit_no."])
        sl["_visit_id"] = sl["_visit_id"].fillna("V" + visit_no)

    sl["_visit_id"] = sl["_visit_id"].fillna("UNKNOWN_VISIT")

    # Build global_session_key for dedup
    sl["_gsk"] = sl["study_id"] + ":" + sl["Subject_code"] + ":" + sl["_visit_id"]

    # Group by session
    session_groups = sl.groupby("_gsk", dropna=False)

    session_pk_map = {}  # global_session_key → session_id
    sessions_inserted = 0
    scans_inserted = 0

    for gsk, group in session_groups:
        first = group.iloc[0]
        study_id = first.get("study_id")
        subject_code = first.get("Subject_code")

        subject_id = subject_pk_map.get((study_id, subject_code))
        if subject_id is None:
            continue

        scan_date = first.get("Scan_Date")
        if pd.notna(scan_date):
            scan_date = str(scan_date)[:10]  # YYYY-MM-DD
        else:
            scan_date = None

        visit_number = None
        if "Visit_no." in group.columns and pd.notna(first.get("Visit_no.")):
            visit_number = str(first["Visit_no."]).strip()

        scanner = None
        if "Scanner" in group.columns and pd.notna(first.get("Scanner")):
            scanner = str(first["Scanner"]).strip()

        session_num = None
        if "session_number" in group.columns and pd.notna(first.get("session_number")):
            session_num = int(first["session_number"])

        protocol = None
        if "MRI_Scanning_protocol" in group.columns and pd.notna(first.get("MRI_Scanning_protocol")):
            protocol = str(int(first["MRI_Scanning_protocol"]))

        visit_id_val = first.get("_visit_id")

        cursor = conn.execute(
            """INSERT INTO sessions
               (subject_id, visit_id, visit_number, scan_date, protocol, scanner, session_number, global_session_key)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (subject_id, visit_id_val, visit_number, scan_date, protocol, scanner, session_num, gsk),
        )
        session_id = cursor.lastrowid
        session_pk_map[gsk] = session_id
        sessions_inserted += 1

        # Insert scans for this session
        for _, scan_row in group.iterrows():
            modality = scan_row.get("Modality") if pd.notna(scan_row.get("Modality")) else None
            sequence = scan_row.get("Sequence") if pd.notna(scan_row.get("Sequence")) else None
            mri_number = None
            if pd.notna(scan_row.get("MRI_Number")):
                mri_number = str(int(scan_row["MRI_Number"]))
            raw_folder = scan_row.get("Raw_data_folder") if pd.notna(scan_row.get("Raw_data_folder")) else None
            raw_file = scan_row.get("Raw_data_file_name") if pd.notna(scan_row.get("Raw_data_file_name")) else None
            preproc = None
            if pd.notna(scan_row.get("preprocesse_data_available")):
                preproc = int(scan_row["preprocesse_data_available"])
            notes = scan_row.get("Notes") if pd.notna(scan_row.get("Notes")) else None

            conn.execute(
                """INSERT INTO scans
                   (session_id, modality, sequence, mri_number, raw_data_folder, raw_data_file_name, preprocessed_available, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (session_id, modality, sequence, mri_number, raw_folder, raw_file, preproc, notes),
            )
            scans_inserted += 1

    conn.commit()
    print(f"  Inserted {sessions_inserted} sessions")
    print(f"  Inserted {scans_inserted} scans")
    return session_pk_map


def main():
    parser = argparse.ArgumentParser(description="Ingest MRI masterlist into SQLite")
    parser.add_argument("--excel", default=DEFAULT_EXCEL, help="Path to Excel workbook")
    parser.add_argument("--db", default=DEFAULT_DB, help="Path to output SQLite database")
    args = parser.parse_args()

    print(f"Source: {args.excel}")
    print(f"Target: {args.db}")

    # Load sheets
    print("\nLoading Excel sheets...")
    session_log = load_and_clean(args.excel, "MRI_session_log")
    cohort_20yr = load_and_clean(args.excel, "20year")
    cohort_grf = load_and_clean(args.excel, "GRF TRS")

    if session_log.empty:
        print("ERROR: MRI_session_log is empty or failed to load.")
        return

    # Normalize key columns
    print("Normalizing columns...")
    session_log["Subject_code"] = normalize_str(session_log["Subject_code"])
    if "unique_visit_ID" in session_log.columns:
        session_log["unique_visit_ID"] = normalize_str(session_log["unique_visit_ID"])

    # Map protocol → study_id
    if "MRI_Scanning_protocol" in session_log.columns:
        session_log["study_id"] = (
            session_log["MRI_Scanning_protocol"]
            .apply(lambda x: PROTOCOL_STUDY_MAP.get(int(x)) if pd.notna(x) else None)
        )
    else:
        session_log["study_id"] = None

    # Create database
    print("\nCreating database...")
    conn = create_database(args.db)

    # Ingest
    print("\nIngesting studies...")
    ingest_studies(conn)

    print("Ingesting subjects...")
    subject_pk_map = ingest_subjects(conn, session_log, cohort_20yr, cohort_grf)

    print("Ingesting sessions and scans...")
    ingest_sessions_and_scans(conn, session_log, subject_pk_map)

    # Summary
    print("\n--- Summary ---")
    for table in ["studies", "subjects", "sessions", "scans", "clinical_assessments", "pipeline_runs"]:
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: {count} rows")

    conn.close()
    print(f"\nDone! Database at: {args.db}")


if __name__ == "__main__":
    main()
