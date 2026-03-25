from __future__ import annotations

from pathlib import Path
import tempfile

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.responses import PlainTextResponse
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.models.schemas import SubmissionResponse, GoogleDriveImportRequest, GoogleDriveImportResponse
from app.parsers.field_parser import parse_cv_text
from app.services.ingestion import (
    UploadValidationError,
    extract_text_from_file,
    move_to_archive,
    save_temp_file,
    validate_upload,
)
from app.services.google_drive import calculate_file_sha256, download_folder_with_gdown, extract_folder_id_from_url
from app.storage.json_store import (
    clear_all_cvs,
    export_submission_profile_excel,
    export_submission_short_excel,
    export_submissions_csv,
    export_submissions_excel,
    get_imported_file_hashes,
    get_imported_file_names,
    get_submission,
    get_submissions_payloads,
    list_submissions,
    save_submission,
    search_submissions,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "web" / "templates"))


def _render(request: Request, template_name: str, active_nav: str, status_code: int = 200, **context):
    payload = {
        "request": request,
        "active_nav": active_nav,
        **context,
    }
    return templates.TemplateResponse(template_name, payload, status_code=status_code)


@router.get("/", response_class=HTMLResponse)
def upload_form(request: Request):
    return _render(request, "upload.html", "upload", result=None, error=None)


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    all_items = list_submissions(limit=5000)
    recent = all_items[:8]
    total_submissions = len(all_items)
    with_email = sum(1 for item in all_items if item.get("email"))
    imported_from_drive = sum(1 for item in all_items if item.get("imported_from") == "google_drive")
    unique_skills: set[str] = set()
    for item in all_items:
        for skill in item.get("skills", []) or []:
            text = str(skill).strip().lower()
            if text:
                unique_skills.add(text)

    return _render(
        request,
        "dashboard.html",
        "dashboard",
        recent=recent,
        total_submissions=total_submissions,
        with_email=with_email,
        imported_from_drive=imported_from_drive,
        unique_skill_count=len(unique_skills),
    )


@router.post("/submit", response_class=HTMLResponse)
async def submit_form(request: Request, file: UploadFile = File(...), note: str = Form(default="")):
    try:
        temp_path, size = save_temp_file(file)
        ext = validate_upload(file.filename, size)
        raw_text, ingest_warnings, metadata = extract_text_from_file(temp_path, ext)
        archived_path = move_to_archive(temp_path, file.filename)
        metadata["archived_file_name"] = archived_path.name
        metadata["archived_file_path"] = str(archived_path)
        parsed = parse_cv_text(raw_text)
        parsed.warnings.extend(ingest_warnings)
        if note.strip():
            metadata["note"] = note.strip()
        parsed.metadata = metadata

        submission_id, output_path = save_submission(file.filename, ext, parsed)

        result = {
            "submission_id": submission_id,
            "file_name": file.filename,
            "warnings": parsed.warnings,
            "skills": parsed.skills,
            "output_path": str(output_path),
        }
        return _render(request, "upload.html", "upload", result=result, error=None)
    except UploadValidationError as exc:
        return _render(request, "upload.html", "upload", result=None, error=str(exc))
    except Exception as exc:
        return _render(
            request,
            "upload.html",
            "upload",
            result=None,
            error=f"Failed to process file: {exc}",
            status_code=500,
        )
    finally:
        if "temp_path" in locals() and temp_path.exists():
            temp_path.unlink(missing_ok=True)


@router.post("/api/v1/cvs/submit", response_model=SubmissionResponse)
async def submit_api(file: UploadFile = File(...)):
    try:
        temp_path, size = save_temp_file(file)
        ext = validate_upload(file.filename, size)
        raw_text, ingest_warnings, metadata = extract_text_from_file(temp_path, ext)
        archived_path = move_to_archive(temp_path, file.filename)
        metadata["archived_file_name"] = archived_path.name
        metadata["archived_file_path"] = str(archived_path)
        parsed = parse_cv_text(raw_text)
        parsed.warnings.extend(ingest_warnings)
        parsed.metadata = metadata
        submission_id, output_path = save_submission(file.filename, ext, parsed)

        return SubmissionResponse(
            submission_id=submission_id,
            status="success",
            file_name=file.filename,
            output_path=str(output_path),
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Processing failed: {exc}") from exc
    finally:
        if "temp_path" in locals() and temp_path.exists():
            temp_path.unlink(missing_ok=True)


@router.get("/api/v1/cvs")
def list_api(
    limit: int = 50,
    skill: str | None = None,
    email: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
):
    if skill or email or from_date or to_date:
        items = search_submissions(
            skill=skill,
            email=email,
            from_date=from_date,
            to_date=to_date,
            limit=limit,
        )
    else:
        items = list_submissions(limit=limit)
    return {"items": items}


@router.get("/submissions", response_class=HTMLResponse)
def submissions_page(
    request: Request,
    single_date: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    cleared: str | None = None,
    deleted_submissions: int = 0,
    deleted_archived: int = 0,
):
    items = list_submissions(limit=100)
    return _render(
        request,
        "submissions.html",
        "submissions",
        submissions=items,
        recent=items[:5],
        single_date=single_date or "",
        from_date=from_date or "",
        to_date=to_date or "",
        cleared=cleared == "1",
        deleted_submissions=deleted_submissions,
        deleted_archived=deleted_archived,
    )


@router.get("/import", response_class=HTMLResponse)
def import_page(request: Request):
    return _render(request, "import.html", "import")


@router.get("/export", response_class=HTMLResponse)
def export_page(request: Request):
    return _render(request, "export.html", "exports", total_records=len(list_submissions(limit=5000)))


@router.post("/submissions/clear")
def clear_submissions_page():
    result = clear_all_cvs()
    return RedirectResponse(
        url=(
            "/submissions?cleared=1"
            f"&deleted_submissions={result['deleted_submissions']}"
            f"&deleted_archived={result['deleted_archived']}"
        ),
        status_code=303,
    )


@router.get("/submissions/{submission_id}", response_class=HTMLResponse)
def submission_detail_page(request: Request, submission_id: str):
    payload = get_submission(submission_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Submission not found")
    return _render(request, "detail.html", "submissions", submission=payload)


@router.get("/api/v1/cvs/export")
def export_api(
    format: str = "json",
    limit: int = 100,
    skill: str | None = None,
    email: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
):
    items = search_submissions(
        skill=skill,
        email=email,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
    )
    payloads = get_submissions_payloads(items)

    out_format = format.strip().lower()
    if out_format == "json":
        return {"count": len(payloads), "items": payloads}

    if out_format == "csv":
        csv_text = export_submissions_csv(payloads)
        return PlainTextResponse(
            csv_text,
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=cv_export.csv"},
        )

    if out_format == "excel":
        from fastapi.responses import StreamingResponse
        excel_bytes = export_submissions_excel(payloads)
        from io import BytesIO
        return StreamingResponse(
            BytesIO(excel_bytes),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=cv_export.xlsx"},
        )

    raise HTTPException(status_code=400, detail="Unsupported export format. Use json, csv, or excel")


@router.get("/api/v1/cvs/{submission_id}/export")
def export_single_submission_api(submission_id: str, format: str = "excel", mode: str = "short"):
    payload = get_submission(submission_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Submission not found")

    out_format = format.strip().lower()
    out_mode = mode.strip().lower()
    if out_format != "excel":
        raise HTTPException(status_code=400, detail="Single submission export currently supports format=excel only")

    from fastapi.responses import StreamingResponse
    from io import BytesIO

    if out_mode == "short":
        excel_bytes = export_submission_short_excel(payload)
        filename = f"cv_profile_{submission_id}.xlsx"
    elif out_mode == "full":
        excel_bytes = export_submission_profile_excel(payload)
        filename = f"cv_profile_{submission_id}.xlsx"
    else:
        raise HTTPException(status_code=400, detail="Unsupported mode. Use mode=short or mode=full")

    return StreamingResponse(
        BytesIO(excel_bytes),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/api/v1/cvs/{submission_id}")
def get_api(submission_id: str):
    payload = get_submission(submission_id)
    if not payload:
        raise HTTPException(status_code=404, detail="Submission not found")
    return payload


@router.post("/api/v1/cvs/import-from-drive", response_model=GoogleDriveImportResponse)
async def import_from_drive(request: GoogleDriveImportRequest):
    """Import CVs from a Google Drive shared folder.
    
    Args:
        request: GoogleDriveImportRequest containing folder_url
        
    Returns:
        GoogleDriveImportResponse with counts and status
    """
    try:
        # Validate and extract folder ID
        extract_folder_id_from_url(request.folder_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid folder URL: {exc}") from exc
    
    imported_count = 0
    skipped_count = 0
    failed_files: list[str] = []
    imported_files: list[str] = []
    
    # Keep filename set for backward compatibility with old index entries.
    previously_imported = get_imported_file_names()
    imported_hashes = get_imported_file_hashes()
    
    # Create temp directory for downloads
    with tempfile.TemporaryDirectory() as temp_dir_str:
        temp_dir = Path(temp_dir_str)
        
        try:
            # Download files from Google Drive folder
            downloaded_files = download_folder_with_gdown(
                request.folder_url,
                temp_dir,
                supported_formats={".pdf", ".docx", ".txt", ".jpg", ".jpeg", ".png"},
            )
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=400, detail=f"Failed to access folder: {exc}") from exc
        
        # Process each downloaded file
        for file_path in downloaded_files:
            original_name = file_path.name
            file_hash = calculate_file_sha256(file_path)
            
            # Prefer content-based dedup, fallback to old filename-based entries.
            if file_hash in imported_hashes or original_name in previously_imported:
                skipped_count += 1
                continue
            
            try:
                # Extract file extension
                ext = file_path.suffix.lstrip(".").lower()
                if ext not in ["pdf", "docx", "txt", "jpg", "jpeg", "png"]:
                    failed_files.append(original_name)
                    continue
                
                # Extract text from file
                raw_text, ingest_warnings, metadata = extract_text_from_file(file_path, ext)
                
                # Move to archive
                archived_path = move_to_archive(file_path, original_name)
                metadata["archived_file_name"] = archived_path.name
                metadata["archived_file_path"] = str(archived_path)
                metadata["import_source"] = "google_drive"
                
                # Parse CV
                parsed = parse_cv_text(raw_text)
                parsed.warnings.extend(ingest_warnings)
                parsed.metadata = metadata
                
                # Save submission with google_drive_file_name for deduplication
                save_submission(
                    original_name,
                    ext,
                    parsed,
                    google_drive_file_name=original_name,
                    google_drive_file_hash=file_hash,
                )
                
                imported_count += 1
                imported_files.append(original_name)
                imported_hashes.add(file_hash)
                
            except Exception as exc:
                failed_files.append(f"{original_name} (error: {str(exc)[:50]})")
    
    return GoogleDriveImportResponse(
        imported_count=imported_count,
        skipped_count=skipped_count,
        failed_files=failed_files,
        imported_files=imported_files,
        status="success" if imported_count > 0 else "no_new_files",
    )
