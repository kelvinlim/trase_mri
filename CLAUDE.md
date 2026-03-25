# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

TRASE MRI is a data engineering project for organizing multi-study MRI research data into a queryable database. Participants may appear across multiple studies, and subject IDs are **not globally unique** across studies — composite keys are required.

The primary data source is `MRI_masterlist_v1.1.xlsx` (8 worksheets). The goal is to normalize this into a SQLite database (planned) with BIDS-compatible session tracking.

## Key Concepts

- **Composite ID strategy**: `global_subject_key = <study>:<subject_code>`, `global_session_key = <subject_key>:<visit>`, `derivative_key = <session_key>:<pipeline>:<version>`
- **Excel error tokens** (`#NAME?`, `#REF!`, etc.) must be converted to null during ingestion
- **Join paths**: Subject-centric (`Subject_code` 1-to-many), Session-centric (`unique_visit_ID` 1-to-many), Protocol enrichment via `Project_modality` sheet
- See `SpreadsheetAnalysis.md` for full workbook structure and data quality observations

## Commands

```bash
# Activate virtual environment
source .venv/bin/activate

# Install dependencies
pip install pandas openpyxl

# Run the profiling/normalization pipeline
python profile_mri_data.py
```

Outputs: `normalized_mri_sessions.csv` (sequence-level), `bids_sessions.csv` (session-level), `data_quality_report.md`.

## Architecture

- `profile_mri_data.py` — Single-script pipeline that loads Excel sheets, normalizes keys, constructs composite IDs, merges project metadata, builds a BIDS-oriented session table, and generates a quality report
- `MRI_masterlist_v1.1.xlsx` — Source data (do not modify programmatically)
- `SpreadsheetAnalysis.md` — Documents workbook structure, join paths, and the phased implementation plan
- `.venv/` — Python 3.13 virtualenv with pandas and openpyxl
