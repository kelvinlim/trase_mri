"""TRASE MRI REST API — FastAPI application."""

from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
import sqlite3

from api.database import get_db
from api.models import (
    ClinicalAssessment,
    PipelineRun,
    PipelineRunCreate,
    PipelineRunUpdate,
    Scan,
    SessionDetail,
    SessionSummary,
    Study,
    SubjectDetail,
    SubjectSummary,
)

app = FastAPI(
    title="TRASE MRI API",
    description="REST API for querying multi-study MRI research data",
    version="0.1.0",
)


# ── Studies ──────────────────────────────────────────────────────────────────


@app.get("/studies", response_model=list[Study])
def list_studies(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT * FROM studies").fetchall()
    return [dict(r) for r in rows]


# ── Subjects ─────────────────────────────────────────────────────────────────


@app.get("/subjects", response_model=list[SubjectSummary])
def list_subjects(
    study_id: Optional[str] = Query(None, description="Filter by study (VS, GRF, HCS20, CRF)"),
    subject_code: Optional[str] = Query(None, description="Filter by subject code"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
):
    query = "SELECT * FROM subjects WHERE 1=1"
    params: list = []

    if study_id:
        query += " AND study_id = ?"
        params.append(study_id)
    if subject_code:
        query += " AND subject_code = ?"
        params.append(subject_code)

    query += " ORDER BY subject_id LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = db.execute(query, params).fetchall()
    return [dict(r) for r in rows]


@app.get("/subjects/{subject_id}", response_model=SubjectDetail)
def get_subject(subject_id: int, db: sqlite3.Connection = Depends(get_db)):
    row = db.execute("SELECT * FROM subjects WHERE subject_id = ?", (subject_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Subject not found")

    sessions = db.execute(
        "SELECT * FROM sessions WHERE subject_id = ? ORDER BY scan_date", (subject_id,)
    ).fetchall()

    return {**dict(row), "sessions": [dict(s) for s in sessions]}


# ── Sessions ─────────────────────────────────────────────────────────────────


@app.get("/subjects/{subject_id}/sessions", response_model=list[SessionSummary])
def list_sessions_for_subject(
    subject_id: int, db: sqlite3.Connection = Depends(get_db)
):
    # Verify subject exists
    if not db.execute("SELECT 1 FROM subjects WHERE subject_id = ?", (subject_id,)).fetchone():
        raise HTTPException(status_code=404, detail="Subject not found")

    rows = db.execute(
        "SELECT * FROM sessions WHERE subject_id = ? ORDER BY scan_date", (subject_id,)
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/sessions/{session_id}", response_model=SessionDetail)
def get_session(session_id: int, db: sqlite3.Connection = Depends(get_db)):
    row = db.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")

    scans = db.execute(
        "SELECT * FROM scans WHERE session_id = ? ORDER BY scan_id", (session_id,)
    ).fetchall()
    assessments = db.execute(
        "SELECT * FROM clinical_assessments WHERE session_id = ?", (session_id,)
    ).fetchall()
    pipeline_runs = db.execute(
        "SELECT * FROM pipeline_runs WHERE session_id = ? ORDER BY created_at", (session_id,)
    ).fetchall()

    return {
        **dict(row),
        "scans": [dict(s) for s in scans],
        "clinical_assessments": [dict(a) for a in assessments],
        "pipeline_runs": [dict(p) for p in pipeline_runs],
    }


# ── Scans ────────────────────────────────────────────────────────────────────


@app.get("/sessions/{session_id}/scans", response_model=list[Scan])
def list_scans_for_session(session_id: int, db: sqlite3.Connection = Depends(get_db)):
    if not db.execute("SELECT 1 FROM sessions WHERE session_id = ?", (session_id,)).fetchone():
        raise HTTPException(status_code=404, detail="Session not found")

    rows = db.execute(
        "SELECT * FROM scans WHERE session_id = ? ORDER BY scan_id", (session_id,)
    ).fetchall()
    return [dict(r) for r in rows]


@app.get("/scans", response_model=list[Scan])
def search_scans(
    modality: Optional[str] = Query(None, description="Filter by modality (Structural, fMRI, DTI, MRS)"),
    sequence: Optional[str] = Query(None, description="Filter by sequence (e.g. T1 MPRAGE)"),
    quality: Optional[str] = Query(None, description="Filter by quality"),
    study_id: Optional[str] = Query(None, description="Filter by study"),
    subject_code: Optional[str] = Query(None, description="Filter by subject code"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
):
    query = """
        SELECT sc.* FROM scans sc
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

    rows = db.execute(query, params).fetchall()
    return [dict(r) for r in rows]


# ── Pipeline Runs ────────────────────────────────────────────────────────────


@app.post("/sessions/{session_id}/pipeline-runs", response_model=PipelineRun, status_code=201)
def create_pipeline_run(
    session_id: int,
    body: PipelineRunCreate,
    db: sqlite3.Connection = Depends(get_db),
):
    if not db.execute("SELECT 1 FROM sessions WHERE session_id = ?", (session_id,)).fetchone():
        raise HTTPException(status_code=404, detail="Session not found")

    cursor = db.execute(
        """INSERT INTO pipeline_runs (session_id, pipeline_name, pipeline_version)
           VALUES (?, ?, ?)""",
        (session_id, body.pipeline_name, body.pipeline_version),
    )
    db.commit()
    row = db.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


@app.patch("/pipeline-runs/{run_id}", response_model=PipelineRun)
def update_pipeline_run(
    run_id: int,
    body: PipelineRunUpdate,
    db: sqlite3.Connection = Depends(get_db),
):
    existing = db.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="Pipeline run not found")

    db.execute(
        """UPDATE pipeline_runs
           SET status = ?, pipeline_version = COALESCE(?, pipeline_version), updated_at = CURRENT_TIMESTAMP
           WHERE run_id = ?""",
        (body.status, body.pipeline_version, run_id),
    )
    db.commit()
    row = db.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)).fetchone()
    return dict(row)


@app.get("/pipeline-runs", response_model=list[PipelineRun])
def list_pipeline_runs(
    session_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
):
    query = "SELECT * FROM pipeline_runs WHERE 1=1"
    params: list = []

    if session_id:
        query += " AND session_id = ?"
        params.append(session_id)
    if status:
        query += " AND status = ?"
        params.append(status)

    query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = db.execute(query, params).fetchall()
    return [dict(r) for r in rows]


# ── Query endpoint ───────────────────────────────────────────────────────────


@app.get("/query/subjects-with-modality", response_model=list[SubjectSummary])
def query_subjects_with_modality(
    modality: str = Query(..., description="Required modality (Structural, fMRI, DTI, MRS)"),
    study_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: sqlite3.Connection = Depends(get_db),
):
    """Find all subjects who have at least one scan of a given modality."""
    query = """
        SELECT DISTINCT su.* FROM subjects su
        JOIN sessions se ON su.subject_id = se.subject_id
        JOIN scans sc ON se.session_id = sc.session_id
        WHERE sc.modality = ?
    """
    params: list = [modality]

    if study_id:
        query += " AND su.study_id = ?"
        params.append(study_id)

    query += " ORDER BY su.subject_id LIMIT ? OFFSET ?"
    params.extend([limit, offset])

    rows = db.execute(query, params).fetchall()
    return [dict(r) for r in rows]


@app.get("/query/session-summary")
def query_session_summary(
    subject_id: Optional[int] = Query(None),
    study_id: Optional[str] = Query(None),
    db: sqlite3.Connection = Depends(get_db),
):
    """Get a summary of sessions with modality counts."""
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

    rows = db.execute(query, params).fetchall()
    return [dict(r) for r in rows]
