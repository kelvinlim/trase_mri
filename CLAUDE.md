# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

TRASE MRI is a data engineering project for organizing multi-study MRI research data into a queryable SQLite database, exposed via a FastAPI REST API and MCP server. Participants may appear across multiple studies, and subject IDs are **not globally unique** across studies — composite keys are required.

The primary data source is `MRI_masterlist_v1.1.xlsx` (8 worksheets). Clinical data columns are currently broken (`#REF!` errors in source) and will be populated separately later.

## Key Concepts

- **Composite ID strategy**: `global_session_key = <study>:<subject_code>:<visit_id>`
- **Protocol → study mapping**: 1901=VS, 2105=GRF, 2202=HCS20, 2206=CRF
- **Excel error tokens** (`#NAME?`, `#REF!`, etc.) are converted to null during ingestion
- **Known source data typos**: "Structrual" → "Structural" (fixed in ingestion)
- See `SpreadsheetAnalysis.md` for full workbook structure and data quality observations

## Commands

```bash
# Activate virtual environment
source .venv/bin/activate

# Install all dependencies
pip install -r requirements.txt

# Run ingestion: Excel → SQLite (drops and recreates db)
python db/ingest.py

# Run ingestion with custom paths
python db/ingest.py --excel path.xlsx --db path.db

# Start the API server (interactive docs at http://127.0.0.1:8000/docs)
uvicorn api.main:app --reload

# Chat with the database using a local LLM (requires Ollama)
python chat.py                          # default: qwen3:8b
python chat.py --model llama3.3:70b-instruct-q4_0  # larger model
python chat.py --think                  # show chain-of-thought
```

## Database Schema (db/schema.sql)

Six normalized tables: `studies`, `subjects`, `sessions`, `scans`, `clinical_assessments` (empty, awaiting data), `pipeline_runs` (empty, for future BIDS derivative tracking).

Key relationships:
- `studies` 1→N `subjects` 1→N `sessions` 1→N `scans`
- `sessions` 1→N `clinical_assessments`
- `sessions` 1→N `pipeline_runs`

## Architecture

- `db/schema.sql` — SQLite schema definition
- `db/ingest.py` — Ingestion pipeline: loads Excel, normalizes, writes to SQLite
- `db/trase_mri.db` — Generated SQLite database (gitignored)
- `api/main.py` — FastAPI app with all REST endpoints
- `api/models.py` — Pydantic request/response schemas
- `api/database.py` — SQLite connection helper and FastAPI dependency
- `MRI_masterlist_v1.1.xlsx` — Source data (do not modify programmatically)
- `SpreadsheetAnalysis.md` — Documents workbook structure, join paths, and phased plan
- `mcp_server/server.py` — MCP server exposing database as Claude Code tools
- `.mcp.json` — MCP server config for Claude Code (auto-detected)
- `chat.py` — Local LLM chat client (Ollama + MCP) for querying the database
- `profile_mri_data.py` — Legacy profiling script (predates SQLite ingestion)

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/studies` | List all studies |
| GET | `/subjects` | List/filter subjects (?study_id, ?subject_code) |
| GET | `/subjects/{id}` | Subject detail with sessions |
| GET | `/subjects/{id}/sessions` | Sessions for a subject |
| GET | `/sessions/{id}` | Session detail with scans, assessments, pipeline runs |
| GET | `/sessions/{id}/scans` | Scans in a session |
| GET | `/scans` | Search scans (?modality, ?sequence, ?quality, ?study_id, ?subject_code) |
| POST | `/sessions/{id}/pipeline-runs` | Create a pipeline run |
| PATCH | `/pipeline-runs/{id}` | Update pipeline run status |
| GET | `/pipeline-runs` | List pipeline runs (?session_id, ?status) |
| GET | `/query/subjects-with-modality` | Find subjects with a given modality |
| GET | `/query/session-summary` | Session summary with modality counts |

All list endpoints support `?limit=` and `?offset=` pagination. DB path can be overridden via `TRASE_MRI_DB` env var.

## MCP Server Tools

The MCP server (`.mcp.json`) exposes these tools to Claude Code:

| Tool | Description |
|------|-------------|
| `list_studies` | List all studies |
| `list_subjects` | List/filter subjects by study |
| `get_subject` | Subject detail with sessions |
| `search_subjects` | Search by study, code, or required modality |
| `list_sessions` | List sessions by subject or study |
| `get_session` | Session detail with scans, assessments, pipeline runs |
| `query_scans` | Search scans by modality, sequence, quality, study, subject |
| `session_summary` | Session summaries with modality counts |
| `database_overview` | High-level stats: row counts, modality distribution |
| `create_pipeline_run` | Create a pipeline run for a session |
| `update_pipeline_status` | Update pipeline run status |

The MCP server starts automatically when Claude Code opens this project (via `.mcp.json`). Restart Claude Code after changes to `mcp_server/server.py`.
