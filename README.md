# CV Data Collector

[![Python](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.116.1-009688.svg)](https://fastapi.tiangolo.com/)
[![Pytest](https://img.shields.io/badge/tests-pytest-success.svg)](https://docs.pytest.org/)
[![License](https://img.shields.io/badge/license-MIT-lightgrey.svg)](#)

CV Data Collector is a FastAPI application for collecting CVs from web uploads, API uploads, and Google Drive shared folders, then extracting structured candidate data and storing it in JSON for search and export.

## Table of Contents

- Overview
- Key Capabilities
- Architecture
- Tech Stack
- Supported File Types
- Prerequisites
- Installation
- Configuration
- Running the Application
- Web Workflows
- API Reference
- Google Drive Import (gdown)
- Data Storage Layout
- Testing
- Operational Notes
- Troubleshooting

## Quick Start

Use these commands for a fresh local run on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Then open:

- Dashboard: http://127.0.0.1:8000/dashboard
- Web UI: http://127.0.0.1:8000/
- API docs: http://127.0.0.1:8000/docs
- Submissions dashboard: http://127.0.0.1:8000/submissions

## Overview

The system is built for CV intake workflows where users need to:

- Accept CVs from multiple channels
- Extract useful candidate fields
- Store all submissions in a lightweight file-based structure
- Search and filter submissions quickly
- Export to JSON, CSV, or Excel

It uses rule-based parsing (no LLM dependency) and supports OCR fallback for scanned documents.

## Key Capabilities

- Web-based CV upload UI
- REST API for CV submission and retrieval
- Google Drive folder import using public share links
- Rule-based extraction for:
  - Name, email, phone
  - Skills
  - Work experience
  - Education
  - Languages
  - Certifications
- OCR fallback for images and scanned PDFs
- JSON-based persistence with index-based listing and filtering
- Bulk export to JSON, CSV, and Excel
- Single-submission Excel export as a professional profile report
- Date-based export from the submissions dashboard
- One-click clear operation for all stored submissions and archived files

## Architecture

Main layers:

- API and web routes: request handling and endpoint orchestration
- Ingestion service: upload validation, extraction dispatch, archive move
- Extractors: format-specific text extraction (PDF, DOCX, TXT, OCR)
- Parser: heuristic and regex-based field extraction
- Storage: file-based JSON persistence and indexed search/export
- Templates: upload, list, and submission detail interfaces

## Tech Stack

- Python 3.12+ (tested on Python 3.14)
- FastAPI
- Uvicorn
- Jinja2
- pdfplumber
- python-docx
- pytesseract
- pdf2image
- Pillow
- openpyxl
- gdown
- pytest
- httpx

## Version Matrix

| Component | Version | Notes |
| --- | --- | --- |
| Python | 3.12+ (tested on 3.14) | Runtime |
| FastAPI | 0.116.1 | API framework |
| Uvicorn | 0.35.0 | ASGI server |
| Jinja2 | 3.1.6 | Template rendering |
| pdfplumber | 0.11.7 | PDF extraction |
| python-docx | 1.2.0 | DOCX extraction |
| pytesseract | 0.3.13 | OCR integration |
| pdf2image | 1.17.0 | PDF OCR preprocessing |
| Pillow | 11.3.0 | Image utilities |
| openpyxl | 3.1.5 | Excel export |
| gdown | >=5.0.0 | Google Drive folder download |
| pytest | 8.4.2 | Test runner |
| httpx | 0.28.1 | API test client |

## Supported File Types

Accepted CV file extensions:

- .pdf
- .docx
- .txt
- .jpg
- .jpeg
- .png

## Prerequisites

### Required

- Python 3.12 or newer
- pip

### Optional (for OCR support)

- Tesseract OCR installed and available in PATH
- Poppler installed and available in PATH (for PDF-to-image conversion)

Without OCR dependencies, text-based files still work and OCR warnings are reported.

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Configuration

Configuration is centralized in app/config.py.

Important settings:

- MAX_UPLOAD_MB: maximum upload size per file
- ALLOWED_EXTENSIONS: accepted file extensions
- DATA_DIR, SUBMISSIONS_DIR, INDEX_FILE: data storage locations
- UPLOAD_TMP_DIR: temporary processing location
- CV_ARCHIVE_DIR: archive location for original CV files

Default archive path:

- C:/Users/<YourUser>/Documents/CV_Submit

## Running the Application

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open:

- Web UI: http://127.0.0.1:8000/
- API docs: http://127.0.0.1:8000/docs
- Submissions dashboard: http://127.0.0.1:8000/submissions

## Web Workflows

### Dashboard

1. Open `/dashboard`
2. Review KPI cards (total submissions, with email, imported from Drive, unique skills)
3. Use Recent Submissions table to jump to candidate details
4. Use Quick Actions for upload, import, export, and submissions

### Upload CV

1. Open the upload page
2. Select a supported file
3. Submit
4. Review extracted output and warnings

Screenshot placeholder:

```text
[Upload Page Screenshot Placeholder]
Path suggestion: docs/screenshots/upload-page.png
Status: Pending capture
```

### Manage Submissions

From the submissions page you can:

- View all indexed submissions
- Open per-submission details
- Download all records as Excel or CSV
- Download date-specific Excel exports
- Download per-submission short Excel summaries
- Clear all submissions and archived files

Screenshot placeholder:

```text
[Submissions Dashboard Screenshot Placeholder]
Path suggestion: docs/screenshots/submissions-dashboard.png
Status: Pending capture
```

### Import from Google Drive

1. Open the submissions dashboard
2. Paste a Google Drive folder URL (or folder ID)
3. Click Import CVs
4. Review imported, skipped, and failed counts

## API Reference

### Submit CV File

- Method: POST
- Path: /api/v1/cvs/submit
- Content-Type: multipart/form-data
- Field: file

Response example:

```json
{
  "submission_id": "uuid",
  "status": "success",
  "file_name": "candidate.pdf",
  "output_path": ".../data/submissions/uuid.json"
}
```

### List Submissions

- Method: GET
- Path: /api/v1/cvs
- Query params:
  - limit
  - skill
  - email
  - from_date (YYYY-MM-DD)
  - to_date (YYYY-MM-DD)

### Get Submission by ID

- Method: GET
- Path: /api/v1/cvs/{submission_id}

### Export Submissions

- Method: GET
- Path: /api/v1/cvs/export
- Query params:
  - format: json | csv | excel
  - skill
  - email
  - from_date
  - to_date
  - limit

Examples:

```text
GET /api/v1/cvs/export?format=excel
GET /api/v1/cvs/export?format=excel&skill=Python
GET /api/v1/cvs/export?format=excel&from_date=2026-03-25&to_date=2026-03-25
```

### Export Single Submission (Excel)

- Method: GET
- Path: /api/v1/cvs/{submission_id}/export
- Query params:
  - format=excel
  - mode=short | mode=full (both return the professional profile workbook for compatibility)

### Import from Google Drive

- Method: POST
- Path: /api/v1/cvs/import-from-drive
- Content-Type: application/json

Request body:

```json
{
  "folder_url": "https://drive.google.com/drive/folders/<folder_id>"
}
```

Response body:

```json
{
  "imported_count": 5,
  "skipped_count": 2,
  "failed_files": ["bad_file.pdf (error: ... )"],
  "imported_files": ["cv1.pdf", "cv2.docx"],
  "status": "success"
}
```

## Google Drive Import (gdown)

The Drive import integration uses gdown and public shared folders.

Behavior:

- Accepts full folder URL or folder ID
- Downloads files from the shared folder
- Filters to supported CV formats only
- Processes files through the same ingestion pipeline as uploads
- Uses SHA-256 content hash deduplication
- Skips files already imported, even if renamed

Import audit fields saved to the index:

- imported_from = google_drive
- imported_at = ISO UTC timestamp
- google_drive_file_name
- google_drive_file_hash

Access requirement:

- Folder must be shared as "Anyone with the link"

## Data Storage Layout

```text
data/
  index.json
  submissions/
    <submission_id>.json
  tmp/
```

Archive directory:

```text
C:/Users/<YourUser>/Documents/CV_Submit/
```

Each submission JSON contains parsed data plus metadata; index.json stores listing/search fields for fast retrieval.

## Testing

Run full test suite:

```powershell
pytest -q
```

Run Google Drive import tests only:

```powershell
pytest tests/test_google_import.py -q
```

## Operational Notes

- If OCR dependencies are unavailable, OCR extraction is skipped with warnings.
- Archive filename collisions are handled safely by unique suffixing.
- Clear All operation removes both submission records and archived CV files.
- Excel exports include merged title rows, freeze panes, auto-filters, zebra rows, and capped auto-fit column sizing.
- Bulk Excel exports are organized into Summary, Experience, Education, and Metadata sheets.

## Troubleshooting

### Uvicorn fails to start on port 8000

- Another process may already be using the port.
- Retry with a different port:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

### Google Drive import returns access errors

- Confirm the folder is shared publicly (Anyone with the link).
- Confirm the URL points to a folder, not a single file.

### OCR text quality is low

- Check source scan quality and resolution.
- Ensure Tesseract and Poppler are installed correctly.
