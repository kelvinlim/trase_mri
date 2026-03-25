"""Pydantic response models for the TRASE MRI API."""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel


# --- Studies ---

class Study(BaseModel):
    study_id: str
    study_name: Optional[str] = None


# --- Subjects ---

class SubjectSummary(BaseModel):
    subject_id: int
    study_id: str
    subject_code: str
    has_mri: Optional[int] = None
    cohort_code: Optional[str] = None


class SubjectDetail(SubjectSummary):
    sessions: list["SessionSummary"] = []


# --- Sessions ---

class SessionSummary(BaseModel):
    session_id: int
    subject_id: int
    visit_id: Optional[str] = None
    visit_number: Optional[str] = None
    scan_date: Optional[str] = None
    protocol: Optional[str] = None
    scanner: Optional[str] = None
    session_number: Optional[int] = None
    global_session_key: Optional[str] = None


class SessionDetail(SessionSummary):
    scans: list["Scan"] = []
    clinical_assessments: list["ClinicalAssessment"] = []
    pipeline_runs: list["PipelineRun"] = []


# --- Scans ---

class Scan(BaseModel):
    scan_id: int
    session_id: int
    modality: Optional[str] = None
    sequence: Optional[str] = None
    mri_number: Optional[str] = None
    raw_data_folder: Optional[str] = None
    raw_data_file_name: Optional[str] = None
    preprocessed_available: Optional[int] = None
    quality: Optional[str] = None
    notes: Optional[str] = None


# --- Clinical Assessments ---

class ClinicalAssessment(BaseModel):
    assessment_id: int
    session_id: int
    dx: Optional[str] = None
    psychosis_yn: Optional[str] = None
    fep_yn: Optional[str] = None
    fep_date: Optional[str] = None
    tresp_yn: Optional[str] = None
    trs_yn: Optional[str] = None
    clozapine_initiation_date: Optional[str] = None
    ultra_yn: Optional[str] = None
    ultra_date: Optional[str] = None


# --- Pipeline Runs ---

class PipelineRun(BaseModel):
    run_id: int
    session_id: int
    pipeline_name: str
    pipeline_version: Optional[str] = None
    status: str = "PENDING"
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class PipelineRunCreate(BaseModel):
    pipeline_name: str
    pipeline_version: Optional[str] = None


class PipelineRunUpdate(BaseModel):
    status: str
    pipeline_version: Optional[str] = None
