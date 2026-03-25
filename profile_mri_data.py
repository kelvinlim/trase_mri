import pandas as pd
import numpy as np
import os

# File paths
EXCEL_FILE = '/Users/kolim/Projects/trase_mri/MRI_masterlist_v1.1.xlsx'
OUTPUT_REPORT = '/Users/kolim/Projects/trase_mri/data_quality_report.md'
OUTPUT_CSV = '/Users/kolim/Projects/trase_mri/normalized_mri_sessions.csv'

# Excel error tokens to convert to NaN
ERROR_TOKENS = ['#NAME?', '#REF!', '#ERROR!', '#VALUE!', '#DIV/0!', '#N/A']

def load_and_clean_sheet(file_path, sheet_name):
    # Depending on openpyxl/pandas version strings may already be parsed or fail
    try:
        df = pd.read_excel(file_path, sheet_name=sheet_name)
    except Exception as e:
        print(f"Error loading {sheet_name}: {e}")
        return pd.DataFrame()
        
    df.replace(ERROR_TOKENS, np.nan, inplace=True)
    return df

def normalize_string_col(series):
    s = series.astype(str).str.strip().replace(['nan', 'None', ''], np.nan)
    # Remove trailing .0 from floats that should be strings
    s = s.str.replace(r'\.0$', '', regex=True)
    return s

def main():
    print("Loading sheets...")
    session_log = load_and_clean_sheet(EXCEL_FILE, 'MRI_session_log')
    unique_sessions = load_and_clean_sheet(EXCEL_FILE, 'Unique_session_list')
    unique_subjects = load_and_clean_sheet(EXCEL_FILE, 'Unique_subject_list')
    project_modality = load_and_clean_sheet(EXCEL_FILE, 'Project_modality')
    
    if session_log.empty:
        print("MRI_session_log is empty or failed to load. Exiting.")
        return

    print("Normalizing keys...")
    # Normalize keys in session_log
    if 'Subject_code' in session_log.columns:
        session_log['Subject_code'] = normalize_string_col(session_log['Subject_code'])
    if 'unique_visit_ID' in session_log.columns:
        session_log['unique_visit_ID'] = normalize_string_col(session_log['unique_visit_ID'])
    if 'MRI_Scanning_protocol' in session_log.columns:
        session_log['protocol'] = normalize_string_col(session_log['MRI_Scanning_protocol'])
    
    # Normalize keys in project_modality
    if not project_modality.empty and 'Project' in project_modality.columns and 'MRI scanning protocol' in project_modality.columns:
        project_modality['protocol'] = normalize_string_col(project_modality['MRI scanning protocol'])
        project_modality['Project'] = normalize_string_col(project_modality['Project'])
        
        # Merge project info into session log
        session_log = session_log.merge(
            project_modality[['protocol', 'Project']].drop_duplicates(subset=['protocol']),
            on='protocol',
            how='left'
        )
    else:
        session_log['Project'] = np.nan
    
    # Fill missing projects with 'UNKNOWN_STUDY'
    session_log['study_or_project'] = session_log['Project'].fillna('UNKNOWN_STUDY')
    
    # Construct global_subject_key
    # global_subject_key = <study_or_project>:<subject_code>
    subj_code = session_log['Subject_code'].fillna('UNKNOWN_SUBJECT')
    session_log['global_subject_key'] = session_log['study_or_project'] + ':' + subj_code
    
    # Construct global_session_key
    # global_session_key = <global_subject_key>:<visit_or_session>
    if 'unique_visit_ID' in session_log.columns:
        visit_id = session_log['unique_visit_ID']
    else:
        visit_id = pd.Series([np.nan] * len(session_log))
        
    if 'Visit_no.' in session_log.columns:
        visit_no = normalize_string_col(session_log['Visit_no.'])
        visit_id = visit_id.fillna('V' + visit_no)
    
    visit_id = visit_id.fillna('UNKNOWN_VISIT')
    session_log['global_session_key'] = session_log['global_subject_key'] + ':' + visit_id
    
    print("Calculating statistics...")
    total_rows = len(session_log)
    unique_global_subjects = session_log['global_subject_key'].nunique()
    unique_global_sessions = session_log['global_session_key'].nunique()
    
    missing_subjects = session_log['Subject_code'].isna().sum() if 'Subject_code' in session_log.columns else total_rows
    missing_projects = session_log['Project'].isna().sum() if 'Project' in session_log.columns else total_rows
    
    # Write output CSV (sequence/scan granularity)
    print(f"Writing normalized data to {OUTPUT_CSV}...")
    session_log.to_csv(OUTPUT_CSV, index=False)
    
    # --- PHASE 4: BIDS-oriented output model ---
    print("Building canonical table at session granularity...")
    # Add derivative tracking fields
    session_table = session_log.groupby('global_session_key', dropna=False).agg(
        global_subject_key=('global_subject_key', 'first'),
        study_or_project=('study_or_project', 'first'),
        subject_code=('Subject_code', 'first'),
        scan_date=('Scan_Date', 'first'),
        protocol=('protocol', 'first'),
        present_modalities=('Modality', lambda x: ', '.join(sorted(set(x.dropna().astype(str)))))
    ).reset_index()
    
    # Add BIDS derivative tracking fields
    session_table['pipeline_name'] = np.nan
    session_table['pipeline_version'] = np.nan
    session_table['pipeline_timestamp'] = np.nan
    session_table['pipeline_status'] = 'PENDING'
    
    bids_output = os.path.join(os.path.dirname(OUTPUT_CSV), 'bids_sessions.csv')
    print(f"Writing session table to {bids_output}...")
    session_table.to_csv(bids_output, index=False)
    
    # Generate Markdown Report
    print("Generating report...")
    global_subj_example = session_log['global_subject_key'].dropna().iloc[0] if not session_log['global_subject_key'].dropna().empty else "N/A"
    global_sess_example = session_log['global_session_key'].dropna().iloc[0] if not session_log['global_session_key'].dropna().empty else "N/A"
    
    report = f"""# MRI Data Quality Report

## Overview
- **Total session sequence rows:** {total_rows}
- **Unique global subjects:** {unique_global_subjects}
- **Unique global sessions:** {unique_global_sessions}

## Missing Data
- **Rows missing Subject_code:** {missing_subjects}
- **Rows missing Project (fallback to UNKNOWN_STUDY):** {missing_projects}

## Key Construction
- **global_subject_key example:** `{global_subj_example}`
- **global_session_key example:** `{global_sess_example}`
"""
    with open(OUTPUT_REPORT, 'w') as f:
        f.write(report)
        
    print("Done!")

if __name__ == "__main__":
    main()
