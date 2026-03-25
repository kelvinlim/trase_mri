# MRI Dataset Reorganization Analysis

Date: 2026-03-23
Workbook analyzed: `MRI_masterlist_v1.1.xlsx`

## Objective
Reorganize MRI data where subject IDs are not globally unique across studies, and support tracking of different processing outputs (BIDS derivatives).

## What Was Learned

### Environment and setup
- Workspace has `python3` but not a `python` alias.
- `python3 -m venv` failed because system `python3-venv` is unavailable.
- A local virtual environment was created successfully using:
  - `pip3 install --user virtualenv`
  - `python3 -m virtualenv .venv`
- Installed packages in `.venv`: `pandas`, `openpyxl`.

### Workbook structure
The workbook contains 8 worksheets:

1. `Guide`
- Documentation/instructions sheet, not a relational data table.

2. `MRI_session_log` (1533 rows, 15 cols)
- Event/session log with sequence-level rows.
- Core columns: `Subject_code`, `unique_visit_ID`, `Visit_no.`, `Scan_Date`, `MRI_Scanning_protocol`, `session_number`, modality/sequence/file fields.

3. `Unique_session_list` (275 rows, 19 cols)
- Session-level rollup with modality presence columns.
- Core columns: `unique_visit_ID`, `subject_code`, `MRI_protocol`, `Scan_Date`.

4. `Unique_subject_list` (177 rows, 29 cols)
- Subject-level rollup with clinical attributes and aggregated modality indicators.
- Core column: `Subject_code`.

5. `Project_modality` (15 rows, 17 cols)
- Lookup from protocol/project to expected modality set.
- Core columns: `Project`, `MRI scanning protocol`.

6. `MRI Summary`
- Report-style summary sheet, not intended as a source join table.

7. `20year`
- Cohort-specific sheet (`Subject_code`, `HCS20_code`, MRI fields).

8. `GRF TRS`
- Cohort-specific sheet (`Subject_code`, `GRF_code`, MRI fields).

### Join paths identified
- Subject-centric: `Unique_subject_list.Subject_code` -> `MRI_session_log.Subject_code` (1-to-many).
- Session-centric: `Unique_session_list.unique_visit_ID` -> `MRI_session_log.unique_visit_ID` (expected 1-to-many from summary to sequence rows).
- Protocol enrichment:
  - `MRI_session_log.MRI_Scanning_protocol` -> `Project_modality.MRI scanning protocol`
  - `Unique_session_list.MRI_protocol` -> `Project_modality.MRI scanning protocol`
- Cohort crosswalks:
  - `20year.Subject_code` and `GRF TRS.Subject_code` -> core subject/session tables.

### Data quality observations (critical)
- Many sheets contain unresolved Excel error tokens (`#NAME?`, `#REF!`, `#ERROR!`, etc.).
- `MRI_session_log` contains many repeated/invalid `unique_visit_ID` values, so it is not currently a strict unique key.
- Subject codes are not globally unique by study, which confirms the need for composite IDs.

## Recommended Identifier Strategy
To avoid collisions across studies and enable derivative tracking:

- `global_subject_key = <study_or_project>:<subject_code>`
- `global_session_key = <global_subject_key>:<visit_or_session>`
- `derivative_key = <global_session_key>:<pipeline_name>:<pipeline_version>`

Notes:
- Where study/project is missing in core session rows, infer via protocol mapping (`Project_modality`).
- Treat Excel error tokens as null during normalization.

## Plan

### Phase 1: Profiling and normalization
1. Load all relevant sheets into pandas.
2. Normalize key columns (`Subject_code`, `subject_code`, `unique_visit_ID`, protocol fields, dates).
3. Convert Excel error tokens to null.
4. Standardize data types and formatting (trim whitespace, consistent string IDs, normalized dates).

### Phase 2: Key construction
1. Construct `global_subject_key` using project/study + subject code.
2. Construct `global_session_key` using subject key + visit/session identifier.
3. Create deterministic fallback rules where visit/session IDs are missing.

### Phase 3: Join validation
1. Measure match rates for each join path.
2. Detect collisions/duplicates for candidate keys.
3. Produce a join quality report showing unmatched records and ambiguous links.

### Phase 4: BIDS-oriented output model
1. Create a canonical table at session granularity with stable IDs.
2. Add derivative tracking fields (`pipeline_name`, `pipeline_version`, timestamps, status).
3. Export normalized tables for downstream migration and BIDS organization.

## Immediate Next Step
Implement a reproducible profiling script that outputs:
- cleaned key columns,
- composite ID columns,
- join match/collision statistics,
- and a CSV/Markdown data quality report.
