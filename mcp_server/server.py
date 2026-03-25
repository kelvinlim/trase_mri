"""
TRASE MRI MCP Server — exposes the SQLite database as tools for Claude Code.

Run with:
    python mcp/server.py
"""

import os
import sqlite3
from typing import Optional

from mcp.server.fastmcp import FastMCP

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT_DIR, "db", "trase_mri.db")
DB_PATH = os.environ.get("TRASE_MRI_DB", DEFAULT_DB)

mcp = FastMCP(
    "trase-mri",
    instructions=(
        "TRASE MRI database server. Use these tools to query multi-study MRI research data. "
        "Studies: VS, GRF, HCS20, CRF. Modalities: Structural, fMRI, DTI, MRS. "
        "Subject IDs are only unique within a study — always include study_id context."
    ),
)


def _get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _rows_to_dicts(rows):
    return [dict(r) for r in rows]


# ── Studies ──────────────────────────────────────────────────────────────────


@mcp.tool()
def list_studies() -> list[dict]:
    """List all studies in the database (VS, GRF, HCS20, CRF)."""
    conn = _get_db()
    rows = conn.execute("SELECT * FROM studies").fetchall()
    conn.close()
    return _rows_to_dicts(rows)


# ── Subjects ─────────────────────────────────────────────────────────────────


@mcp.tool()
def list_subjects(
    study_id: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    """List subjects, optionally filtered by study_id (VS, GRF, HCS20, CRF)."""
    conn = _get_db()
    query = "SELECT * FROM subjects WHERE 1=1"
    params: list = []
    if study_id:
        query += " AND study_id = ?"
        params.append(study_id)
    query += " ORDER BY subject_id LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return _rows_to_dicts(rows)


@mcp.tool()
def get_subject(subject_id: int) -> dict:
    """Get full detail for a subject including all their sessions."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM subjects WHERE subject_id = ?", (subject_id,)).fetchone()
    if not row:
        conn.close()
        return {"error": "Subject not found"}

    sessions = conn.execute(
        "SELECT * FROM sessions WHERE subject_id = ? ORDER BY scan_date", (subject_id,)
    ).fetchall()
    conn.close()

    result = dict(row)
    result["sessions"] = _rows_to_dicts(sessions)
    return result


@mcp.tool()
def search_subjects(
    study_id: Optional[str] = None,
    subject_code: Optional[str] = None,
    has_modality: Optional[str] = None,
    limit: int = 100,
) -> list[dict]:
    """
    Search subjects by study, subject_code, or required modality.
    has_modality filters to subjects with at least one scan of that type
    (Structural, fMRI, DTI, MRS).
    """
    conn = _get_db()

    if has_modality:
        query = """
            SELECT DISTINCT su.* FROM subjects su
            JOIN sessions se ON su.subject_id = se.subject_id
            JOIN scans sc ON se.session_id = sc.session_id
            WHERE sc.modality = ?
        """
        params: list = [has_modality]
    else:
        query = "SELECT * FROM subjects WHERE 1=1"
        params = []

    if study_id:
        query += " AND su.study_id = ?" if has_modality else " AND study_id = ?"
        params.append(study_id)
    if subject_code:
        query += " AND su.subject_code = ?" if has_modality else " AND subject_code = ?"
        params.append(subject_code)

    query += " ORDER BY su.subject_id LIMIT ?" if has_modality else " ORDER BY subject_id LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    conn.close()
    return _rows_to_dicts(rows)


# ── Sessions ─────────────────────────────────────────────────────────────────


@mcp.tool()
def list_sessions(
    subject_id: Optional[int] = None,
    study_id: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    """List sessions, optionally filtered by subject_id or study_id."""
    conn = _get_db()
    query = """
        SELECT se.*, su.study_id, su.subject_code
        FROM sessions se
        JOIN subjects su ON se.subject_id = su.subject_id
        WHERE 1=1
    """
    params: list = []
    if subject_id:
        query += " AND se.subject_id = ?"
        params.append(subject_id)
    if study_id:
        query += " AND su.study_id = ?"
        params.append(study_id)
    query += " ORDER BY se.scan_date LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return _rows_to_dicts(rows)


@mcp.tool()
def get_session(session_id: int) -> dict:
    """Get full session detail including scans, clinical assessments, and pipeline runs."""
    conn = _get_db()
    row = conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not row:
        conn.close()
        return {"error": "Session not found"}

    scans = conn.execute(
        "SELECT * FROM scans WHERE session_id = ? ORDER BY scan_id", (session_id,)
    ).fetchall()
    assessments = conn.execute(
        "SELECT * FROM clinical_assessments WHERE session_id = ?", (session_id,)
    ).fetchall()
    pipeline_runs = conn.execute(
        "SELECT * FROM pipeline_runs WHERE session_id = ? ORDER BY created_at", (session_id,)
    ).fetchall()
    conn.close()

    result = dict(row)
    result["scans"] = _rows_to_dicts(scans)
    result["clinical_assessments"] = _rows_to_dicts(assessments)
    result["pipeline_runs"] = _rows_to_dicts(pipeline_runs)
    return result


# ── Scans ────────────────────────────────────────────────────────────────────


@mcp.tool()
def query_scans(
    modality: Optional[str] = None,
    sequence: Optional[str] = None,
    quality: Optional[str] = None,
    study_id: Optional[str] = None,
    subject_code: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict]:
    """
    Search scans across all subjects and sessions.
    Filter by modality (Structural, fMRI, DTI, MRS), sequence, quality, study, or subject.
    """
    conn = _get_db()
    query = """
        SELECT sc.*, se.scan_date, se.global_session_key, su.study_id, su.subject_code
        FROM scans sc
        JOIN sessions se ON sc.session_id = se.session_id
        JOIN subjects su ON se.subject_id = su.subject_id
        WHERE 1=1
    """
    params: list = []

    if modality:
        query += " AND sc.modality = ?"
        params.append(modality)
    if sequence:
        query += " AND sc.sequence = ?"
        params.append(sequence)
    if quality:
        query += " AND sc.quality = ?"
        params.append(quality)
    if study_id:
        query += " AND su.study_id = ?"
        params.append(study_id)
    if subject_code:
        query += " AND su.subject_code = ?"
        params.append(subject_code)

    query += " ORDER BY sc.scan_id LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = conn.execute(query, params).fetchall()
    conn.close()
    return _rows_to_dicts(rows)


# ── Summary / Analytics ──────────────────────────────────────────────────────


@mcp.tool()
def session_summary(
    subject_id: Optional[int] = None,
    study_id: Optional[str] = None,
) -> list[dict]:
    """
    Get a summary of sessions with scan counts and modality breakdown.
    Useful for quickly understanding what data is available.
    """
    conn = _get_db()
    query = """
        SELECT
            se.session_id,
            su.study_id,
            su.subject_code,
            se.scan_date,
            se.protocol,
            COUNT(sc.scan_id) as total_scans,
            COUNT(DISTINCT sc.modality) as distinct_modalities,
            GROUP_CONCAT(DISTINCT sc.modality) as modalities
        FROM sessions se
        JOIN subjects su ON se.subject_id = su.subject_id
        LEFT JOIN scans sc ON se.session_id = sc.session_id
        WHERE 1=1
    """
    params: list = []
    if subject_id:
        query += " AND su.subject_id = ?"
        params.append(subject_id)
    if study_id:
        query += " AND su.study_id = ?"
        params.append(study_id)
    query += " GROUP BY se.session_id ORDER BY se.scan_date"

    rows = conn.execute(query, params).fetchall()
    conn.close()
    return _rows_to_dicts(rows)


@mcp.tool()
def database_overview() -> dict:
    """Get a high-level overview of the database: row counts, studies, modalities."""
    conn = _get_db()
    overview = {}
    for table in ["studies", "subjects", "sessions", "scans", "clinical_assessments", "pipeline_runs"]:
        overview[f"{table}_count"] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    overview["studies"] = _rows_to_dicts(conn.execute("SELECT * FROM studies").fetchall())

    modalities = conn.execute(
        "SELECT modality, COUNT(*) as count FROM scans GROUP BY modality ORDER BY count DESC"
    ).fetchall()
    overview["modality_distribution"] = _rows_to_dicts(modalities)

    subjects_per_study = conn.execute(
        "SELECT study_id, COUNT(*) as count FROM subjects GROUP BY study_id"
    ).fetchall()
    overview["subjects_per_study"] = _rows_to_dicts(subjects_per_study)

    conn.close()
    return overview


# ── Pipeline Runs ────────────────────────────────────────────────────────────


@mcp.tool()
def create_pipeline_run(
    session_id: int,
    pipeline_name: str,
    pipeline_version: Optional[str] = None,
) -> dict:
    """Create a new pipeline run for a session. Returns the created run."""
    conn = _get_db()
    if not conn.execute("SELECT 1 FROM sessions WHERE session_id = ?", (session_id,)).fetchone():
        conn.close()
        return {"error": "Session not found"}

    cursor = conn.execute(
        "INSERT INTO pipeline_runs (session_id, pipeline_name, pipeline_version) VALUES (?, ?, ?)",
        (session_id, pipeline_name, pipeline_version),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (cursor.lastrowid,)).fetchone()
    conn.close()
    return dict(row)


@mcp.tool()
def update_pipeline_status(
    run_id: int,
    status: str,
) -> dict:
    """Update the status of a pipeline run (e.g. PENDING, RUNNING, COMPLETED, FAILED)."""
    conn = _get_db()
    existing = conn.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)).fetchone()
    if not existing:
        conn.close()
        return {"error": "Pipeline run not found"}

    conn.execute(
        "UPDATE pipeline_runs SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE run_id = ?",
        (status, run_id),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)).fetchone()
    conn.close()
    return dict(row)


if __name__ == "__main__":
    mcp.run()
