# trase_mri

Multi-study MRI research data management system. Participants may appear across multiple studies, each with a variety of imaging, clinical, and cognition measures.

## Objectives

1. Organize the data in a database so that it can be easily queried to identify persons who have a specific combination of scans, scan quality, age, sex, symptom severity, etc.
2. Create a normalized schema of the data in the xlsx file workbook that can be used to store the data.
3. For demo purposes, we use a local SQLite database.
4. Store the data so that it can be easily accessed programmatically (no manual error-prone operations in Excel!).
5. Future-proof data organization so that it can be understood by agents by exposing the data through a REST API using FastAPI.
6. Using the REST API and MCP server, use Claude Code to ask questions such as list all the subjects, list all the data we have for a subject.

## Quick Start

```bash
# Set up environment
source .venv/bin/activate
pip install -r requirements.txt

# Ingest data from Excel → SQLite
python db/ingest.py

# Start the REST API (docs at http://127.0.0.1:8000/docs)
uvicorn api.main:app --reload
```

## Architecture

- **Data source**: `MRI_masterlist_v1.1.xlsx` — 8 worksheets, 4 studies (VS, GRF, HCS20, CRF), 196 subjects, 1,533 scans
- **Database**: SQLite with 6 normalized tables (`studies`, `subjects`, `sessions`, `scans`, `clinical_assessments`, `pipeline_runs`)
- **REST API**: FastAPI with 12 endpoints for querying and managing data
- **MCP Server**: 11 tools for direct Claude Code integration (auto-configured via `.mcp.json`)

See [CLAUDE.md](CLAUDE.md) for detailed schema, endpoints, and MCP tool documentation.
