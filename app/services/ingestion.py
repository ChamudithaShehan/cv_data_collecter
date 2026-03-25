from __future__ import annotations

from pathlib import Path
import shutil
from uuid import uuid4

from fastapi import UploadFile

from app.config import ALLOWED_EXTENSIONS, CV_ARCHIVE_DIR, MAX_UPLOAD_MB, UPLOAD_TMP_DIR
from app.extractors.docx_extractor import extract_docx_text
from app.extractors.ocr_extractor import extract_image_text, extract_pdf_with_ocr
from app.extractors.pdf_extractor import extract_pdf_text
from app.extractors.text_extractor import extract_text_file


class UploadValidationError(ValueError):
    pass


def _extension(file_name: str) -> str:
    return Path(file_name).suffix.lower().replace(".", "")


def validate_upload(file_name: str, file_size: int) -> str:
    ext = _extension(file_name)
    if ext not in ALLOWED_EXTENSIONS:
        raise UploadValidationError(f"Unsupported file type: {ext}")

    if file_size > (MAX_UPLOAD_MB * 1024 * 1024):
        raise UploadValidationError(f"File exceeds {MAX_UPLOAD_MB}MB limit")

    return ext


def save_temp_file(upload: UploadFile) -> tuple[Path, int]:
    target = UPLOAD_TMP_DIR / upload.filename
    with target.open("wb") as handle:
        shutil.copyfileobj(upload.file, handle)
    file_size = target.stat().st_size
    return target, file_size


def move_to_archive(file_path: Path, original_file_name: str) -> Path:
    safe_name = Path(original_file_name or "uploaded_cv").name
    stem = Path(safe_name).stem or "uploaded_cv"
    suffix = Path(safe_name).suffix
    target = CV_ARCHIVE_DIR / safe_name

    if target.exists():
        target = CV_ARCHIVE_DIR / f"{stem}_{uuid4().hex[:8]}{suffix}"

    try:
        return Path(shutil.move(str(file_path), str(target)))
    except Exception as exc:
        raise UploadValidationError(f"Failed to move file to archive: {exc}") from exc


def extract_text_from_file(file_path: Path, ext: str) -> tuple[str, list[str], dict]:
    warnings: list[str] = []
    metadata: dict = {"source_extension": ext, "ocr_used": False}

    if ext == "pdf":
        text = extract_pdf_text(file_path)
        if len(text) < 40:
            warnings.append("Low text detected in PDF, OCR fallback attempted")
            try:
                text = extract_pdf_with_ocr(file_path)
                metadata["ocr_used"] = True
            except Exception as exc:
                warnings.append(f"OCR fallback failed for PDF: {exc}")
    elif ext == "docx":
        text = extract_docx_text(file_path)
    elif ext == "txt":
        text = extract_text_file(file_path)
    elif ext in {"jpg", "jpeg", "png"}:
        text = extract_image_text(file_path)
        metadata["ocr_used"] = True
    else:
        raise UploadValidationError(f"Unsupported extension {ext}")

    if not text.strip():
        warnings.append("No readable text extracted from uploaded file")

    return text, warnings, metadata
