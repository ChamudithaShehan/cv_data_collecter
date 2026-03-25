from __future__ import annotations

import json
from datetime import date
from datetime import datetime
from io import StringIO
from pathlib import Path
from uuid import uuid4
import csv

from app.config import CV_ARCHIVE_DIR, INDEX_FILE, SUBMISSIONS_DIR
from app.models.schemas import ParsedCvData


def _read_index() -> list[dict]:
    if not INDEX_FILE.exists():
        return []
    return json.loads(INDEX_FILE.read_text(encoding="utf-8"))


def _write_index(items: list[dict]) -> None:
    INDEX_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_created_at(value: str) -> date | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def save_submission(
    file_name: str,
    file_ext: str,
    parsed: ParsedCvData,
    google_drive_file_name: str | None = None,
    google_drive_file_hash: str | None = None,
) -> tuple[str, Path]:
    submission_id = str(uuid4())
    payload = {
        "submission_id": submission_id,
        "created_at": datetime.utcnow().isoformat() + "Z",
        "file_name": file_name,
        "file_extension": file_ext,
        "status": "success",
        "data": parsed.model_dump(),
    }

    output_path = SUBMISSIONS_DIR / f"{submission_id}.json"
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    index = _read_index()
    index_entry = {
        "submission_id": submission_id,
        "created_at": payload["created_at"],
        "file_name": file_name,
        "email": (parsed.contact.email or "").lower(),
        "skills": [skill.lower() for skill in parsed.skills],
        "output_path": str(output_path),
        "archived_file_path": str(parsed.metadata.get("archived_file_path", "")),
    }
    if google_drive_file_name:
        index_entry["google_drive_file_name"] = google_drive_file_name
        index_entry["imported_from"] = "google_drive"
        index_entry["imported_at"] = payload["created_at"]
    if google_drive_file_hash:
        index_entry["google_drive_file_hash"] = google_drive_file_hash
    
    index.insert(0, index_entry)
    _write_index(index)

    return submission_id, output_path


def list_submissions(limit: int = 50) -> list[dict]:
    return _read_index()[:limit]


def search_submissions(
    *,
    skill: str | None = None,
    email: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    limit: int = 50,
) -> list[dict]:
    all_items = _read_index()

    want_skill = (skill or "").strip().lower()
    want_email = (email or "").strip().lower()
    want_from = _parse_iso_date(from_date)
    want_to = _parse_iso_date(to_date)

    filtered: list[dict] = []
    for item in all_items:
        if want_email:
            item_email = (item.get("email") or "").lower()
            if item_email != want_email:
                continue

        if want_skill:
            item_skills = [str(s).lower() for s in (item.get("skills") or [])]
            if want_skill not in item_skills:
                continue

        created = _parse_created_at(str(item.get("created_at", "")))
        if want_from and (not created or created < want_from):
            continue
        if want_to and (not created or created > want_to):
            continue

        filtered.append(item)
        if len(filtered) >= limit:
            break

    return filtered


def get_submissions_payloads(items: list[dict]) -> list[dict]:
    payloads: list[dict] = []
    for item in items:
        sid = str(item.get("submission_id", "")).strip()
        if not sid:
            continue
        payload = get_submission(sid)
        if payload:
            payloads.append(payload)
    return payloads


def export_submissions_csv(payloads: list[dict]) -> str:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "submission_id",
        "created_at",
        "file_name",
        "email",
        "phone",
        "skills",
        "experience_count",
        "education_count",
    ])

    for payload in payloads:
        data = payload.get("data", {})
        contact = data.get("contact", {})
        writer.writerow([
            payload.get("submission_id", ""),
            payload.get("created_at", ""),
            payload.get("file_name", ""),
            contact.get("email", ""),
            contact.get("phone", ""),
            "; ".join(data.get("skills", [])),
            len(data.get("experience", [])),
            len(data.get("education", [])),
        ])

    return output.getvalue()


def _apply_title_row(ws, title: str, max_col: int) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    ws.merge_cells(f"A1:{get_column_letter(max_col)}1")
    cell = ws["A1"]
    cell.value = title
    cell.font = Font(size=14, bold=True, color="FFFFFF")
    cell.fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    cell.alignment = Alignment(horizontal="center", vertical="center")


def _apply_table_header(ws, row: int, max_col: int) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill

    fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    font = Font(bold=True, color="FFFFFF")
    for col in range(1, max_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(wrap_text=True, vertical="center")


def _apply_zebra_rows(ws, start_row: int, end_row: int, max_col: int) -> None:
    from openpyxl.styles import PatternFill

    alt_fill = PatternFill(start_color="F3F6FA", end_color="F3F6FA", fill_type="solid")
    for row in range(start_row, end_row + 1):
        if (row - start_row) % 2 == 1:
            for col in range(1, max_col + 1):
                ws.cell(row=row, column=col).fill = alt_fill


def _auto_fit_columns(ws, min_width: int = 10, max_width: int = 48) -> None:
    from openpyxl.utils import get_column_letter

    for col in range(1, ws.max_column + 1):
        max_len = 0
        for row in range(1, ws.max_row + 1):
            value = ws.cell(row=row, column=col).value
            if value is None:
                continue
            text = str(value)
            line_len = max((len(line) for line in text.splitlines()), default=0)
            if line_len > max_len:
                max_len = line_len

        width = max(min_width, min(max_width, max_len + 2))
        ws.column_dimensions[get_column_letter(col)].width = width


def _add_import_source_validation(ws, column_letter: str, start_row: int, end_row: int) -> None:
    from openpyxl.worksheet.datavalidation import DataValidation

    if end_row < start_row:
        return
    dv = DataValidation(type="list", formula1='"upload,google_drive"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"{column_letter}{start_row}:{column_letter}{end_row}")


def _format_experience_items(items: list[dict]) -> str:
    lines: list[str] = []
    for exp in items:
        title = (exp.get("title") or "Role").strip()
        company = (exp.get("company") or "").strip()
        start = (exp.get("start_date") or "?").strip() or "?"
        end = (exp.get("end_date") or "Present").strip() or "Present"
        description = (exp.get("description") or "").strip()

        line = title
        if company:
            line += f" at {company}"
        line += f" ({start} - {end})"
        if description:
            line += f" - {description}"
        lines.append(line)
    return "\n".join(lines)


def _format_education_items(items: list[dict]) -> str:
    lines: list[str] = []
    for edu in items:
        degree = (edu.get("degree") or "").strip()
        institution = (edu.get("institution") or "").strip()
        year = (edu.get("year") or "").strip()
        line = degree or institution or "Education"
        if degree and institution:
            line = f"{degree} - {institution}"
        if year:
            line = f"{line} ({year})"
        lines.append(line)
    return "\n".join(lines)


def export_submissions_excel(payloads: list[dict]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter
    from io import BytesIO

    wb = Workbook()
    summary_ws = wb.active
    summary_ws.title = "Summary"

    summary_headers = [
        "Submission ID",
        "Created At",
        "File Name",
        "Name",
        "Email",
        "Phone",
        "Skills Count",
        "Top Skills",
        "Experience Count",
        "Education Count",
        "Languages",
        "Certifications",
        "Import Source",
        "Warnings",
    ]
    _apply_title_row(summary_ws, "CV Submissions - Summary", len(summary_headers))
    summary_ws.append(summary_headers)
    _apply_table_header(summary_ws, 2, len(summary_headers))

    exp_ws = wb.create_sheet("Experience")
    exp_headers = [
        "Submission ID",
        "Candidate Name",
        "Title",
        "Company",
        "Start Date",
        "End Date",
        "Description",
    ]
    _apply_title_row(exp_ws, "Work Experience Details", len(exp_headers))
    exp_ws.append(exp_headers)
    _apply_table_header(exp_ws, 2, len(exp_headers))

    edu_ws = wb.create_sheet("Education")
    edu_headers = [
        "Submission ID",
        "Candidate Name",
        "Degree",
        "Institution",
        "Year",
    ]
    _apply_title_row(edu_ws, "Education Details", len(edu_headers))
    edu_ws.append(edu_headers)
    _apply_table_header(edu_ws, 2, len(edu_headers))

    meta_ws = wb.create_sheet("Metadata")
    meta_headers = [
        "Submission ID",
        "File Name",
        "Archived File Path",
        "Import Source",
        "Imported At",
        "Drive File Name",
        "Drive File Hash",
        "Warning Count",
        "Warnings",
    ]
    _apply_title_row(meta_ws, "Import and Processing Metadata", len(meta_headers))
    meta_ws.append(meta_headers)
    _apply_table_header(meta_ws, 2, len(meta_headers))

    for payload in payloads:
        data = payload.get("data", {})
        contact = data.get("contact", {})
        metadata = data.get("metadata", {})
        skills = data.get("skills", []) or []
        experience = data.get("experience", []) or []
        education = data.get("education", []) or []
        languages = data.get("languages", []) or []
        certs = data.get("certifications", []) or []
        warnings = data.get("warnings", []) or []
        import_source = metadata.get("import_source") or "upload"

        summary_ws.append([
            payload.get("submission_id", ""),
            payload.get("created_at", ""),
            payload.get("file_name", ""),
            contact.get("name", ""),
            contact.get("email", ""),
            contact.get("phone", ""),
            len(skills),
            ", ".join(skills[:8]),
            len(experience),
            len(education),
            ", ".join(languages),
            ", ".join(certs),
            import_source,
            len(warnings),
        ])

        if experience:
            for exp in experience:
                exp_ws.append([
                    payload.get("submission_id", ""),
                    contact.get("name", ""),
                    exp.get("title", ""),
                    exp.get("company", ""),
                    exp.get("start_date", ""),
                    exp.get("end_date", ""),
                    exp.get("description", ""),
                ])
        else:
            exp_ws.append([payload.get("submission_id", ""), contact.get("name", ""), "", "", "", "", ""])

        if education:
            for edu in education:
                edu_ws.append([
                    payload.get("submission_id", ""),
                    contact.get("name", ""),
                    edu.get("degree", ""),
                    edu.get("institution", ""),
                    edu.get("year", ""),
                ])
        else:
            edu_ws.append([payload.get("submission_id", ""), contact.get("name", ""), "", "", ""])

        meta_ws.append([
            payload.get("submission_id", ""),
            payload.get("file_name", ""),
            metadata.get("archived_file_path", ""),
            import_source,
            metadata.get("imported_at", ""),
            metadata.get("google_drive_file_name", ""),
            metadata.get("google_drive_file_hash", ""),
            len(warnings),
            "\n".join(warnings),
        ])

    for ws in [summary_ws, exp_ws, edu_ws, meta_ws]:
        ws.freeze_panes = "A3"
        ws.auto_filter.ref = f"A2:{get_column_letter(ws.max_column)}{ws.max_row}"
        _auto_fit_columns(ws)

        for row in ws.iter_rows(min_row=3, max_row=ws.max_row):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")

    _apply_zebra_rows(summary_ws, 3, summary_ws.max_row, summary_ws.max_column)
    _apply_zebra_rows(exp_ws, 3, exp_ws.max_row, exp_ws.max_column)
    _apply_zebra_rows(edu_ws, 3, edu_ws.max_row, edu_ws.max_column)
    _apply_zebra_rows(meta_ws, 3, meta_ws.max_row, meta_ws.max_column)

    _add_import_source_validation(summary_ws, "M", 3, summary_ws.max_row)
    _add_import_source_validation(meta_ws, "D", 3, meta_ws.max_row)

    # Save to bytes
    output = BytesIO()
    wb.save(output)
    return output.getvalue()


def export_submission_profile_excel(payload: dict) -> bytes:
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    data = payload.get("data", {})
    contact = data.get("contact", {})

    wb = Workbook()
    ws = wb.active
    ws.title = "Candidate Profile"

    ws.merge_cells("A1:F1")
    ws["A1"] = "Candidate Professional Profile"
    ws["A1"].font = Font(size=15, bold=True, color="FFFFFF")
    ws["A1"].fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")

    ws.append(["Submission ID", payload.get("submission_id", ""), "Created At", payload.get("created_at", ""), "File Name", payload.get("file_name", "")])
    ws.append(["Name", contact.get("name", ""), "Email", contact.get("email", ""), "Phone", contact.get("phone", "")])

    ws.append(["Core Skills", ", ".join(data.get("skills", []) or []), "Languages", ", ".join(data.get("languages", []) or []), "Certifications", ", ".join(data.get("certifications", []) or [])])

    section_fill = PatternFill(start_color="DCE6F1", end_color="DCE6F1", fill_type="solid")
    section_font = Font(bold=True, color="1F4E78")

    ws.append(["Work Experience", "", "", "", "", ""])
    ws.merge_cells(f"A{ws.max_row}:F{ws.max_row}")
    ws[f"A{ws.max_row}"].fill = section_fill
    ws[f"A{ws.max_row}"].font = section_font

    ws.append(["Title", "Company", "Start Date", "End Date", "Description", ""])
    exp_header_row = ws.max_row
    for exp in data.get("experience", []) or []:
        ws.append([
            exp.get("title", ""),
            exp.get("company", ""),
            exp.get("start_date", ""),
            exp.get("end_date", ""),
            exp.get("description", ""),
            "",
        ])
    if not (data.get("experience", []) or []):
        ws.append(["", "", "", "", "", ""])

    ws.append(["Education", "", "", "", "", ""])
    ws.merge_cells(f"A{ws.max_row}:F{ws.max_row}")
    ws[f"A{ws.max_row}"].fill = section_fill
    ws[f"A{ws.max_row}"].font = section_font

    ws.append(["Degree", "Institution", "Year", "", "", ""])
    edu_header_row = ws.max_row
    for edu in data.get("education", []) or []:
        ws.append([
            edu.get("degree", ""),
            edu.get("institution", ""),
            edu.get("year", ""),
            "",
            "",
            "",
        ])
    if not (data.get("education", []) or []):
        ws.append(["", "", "", "", "", ""])

    ws.append(["Warnings", "", "", "", "", ""])
    ws.merge_cells(f"A{ws.max_row}:F{ws.max_row}")
    ws[f"A{ws.max_row}"].fill = section_fill
    ws[f"A{ws.max_row}"].font = section_font
    ws.append(["; ".join(data.get("warnings", []) or []), "", "", "", "", ""])
    ws.merge_cells(f"A{ws.max_row}:F{ws.max_row}")

    _apply_table_header(ws, exp_header_row, 6)
    _apply_table_header(ws, edu_header_row, 6)
    _auto_fit_columns(ws)
    ws.freeze_panes = "A5"

    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=1, max_col=6):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    _apply_zebra_rows(ws, exp_header_row + 1, max(exp_header_row + 1, edu_header_row - 2), 6)

    output = BytesIO()
    wb.save(output)
    return output.getvalue()


def export_submission_short_excel(payload: dict) -> bytes:
    # Legacy wrapper: short mode now maps to professional profile layout.
    return export_submission_profile_excel(payload)


def get_submission(submission_id: str) -> dict | None:
    candidate = SUBMISSIONS_DIR / f"{submission_id}.json"
    if not candidate.exists():
        return None
    return json.loads(candidate.read_text(encoding="utf-8"))


def get_imported_file_names() -> set[str]:
    """Get all previously imported Google Drive file names to avoid re-imports.
    
    Returns:
        Set of file names that have already been imported from Google Drive
    """
    index = _read_index()
    imported_names: set[str] = set()
    for item in index:
        drive_name = item.get("google_drive_file_name")
        if drive_name:
            imported_names.add(drive_name)
    return imported_names


def get_imported_file_hashes() -> set[str]:
    """Get all previously imported Google Drive file hashes to avoid re-imports."""
    index = _read_index()
    imported_hashes: set[str] = set()
    for item in index:
        drive_hash = item.get("google_drive_file_hash")
        if drive_hash:
            imported_hashes.add(str(drive_hash))
    return imported_hashes


def clear_all_cvs() -> dict:
    deleted_submissions = 0
    deleted_archived = 0

    for file_path in SUBMISSIONS_DIR.glob("*.json"):
        if file_path.is_file():
            file_path.unlink(missing_ok=True)
            deleted_submissions += 1

    _write_index([])

    if CV_ARCHIVE_DIR.exists():
        for file_path in CV_ARCHIVE_DIR.iterdir():
            if file_path.is_file():
                file_path.unlink(missing_ok=True)
                deleted_archived += 1

    return {
        "deleted_submissions": deleted_submissions,
        "deleted_archived": deleted_archived,
    }
