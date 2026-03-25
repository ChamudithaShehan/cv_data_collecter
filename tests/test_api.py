import io
from datetime import datetime, timedelta
from openpyxl import load_workbook

import pytest
from fastapi.testclient import TestClient

from app.main import app
import app.storage.json_store as json_store
import app.services.ingestion as ingestion


client = TestClient(app)


@pytest.fixture(autouse=True)
def isolate_storage(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    submissions = data_dir / "submissions"
    tmp_upload = data_dir / "tmp"
    archive_dir = data_dir / "archive"
    submissions.mkdir(parents=True, exist_ok=True)
    tmp_upload.mkdir(parents=True, exist_ok=True)
    archive_dir.mkdir(parents=True, exist_ok=True)
    index_file = data_dir / "index.json"

    monkeypatch.setattr(json_store, "SUBMISSIONS_DIR", submissions)
    monkeypatch.setattr(json_store, "INDEX_FILE", index_file)
    monkeypatch.setattr(json_store, "CV_ARCHIVE_DIR", archive_dir)
    monkeypatch.setattr(ingestion, "UPLOAD_TMP_DIR", tmp_upload)
    monkeypatch.setattr(ingestion, "CV_ARCHIVE_DIR", archive_dir)


def test_home_page_loads():
    response = client.get("/")
    assert response.status_code == 200
    assert "CV Data Collector" in response.text


def test_dashboard_page_loads():
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "Dashboard" in response.text
    assert "Total Submissions" in response.text


def test_search_and_export_filters_work():
    cv_text = b"""
    Anna Doe
    anna@example.com
    +1 555 222 3333

    Skills
    Python, SQL

    Experience
    Data Engineer at Example Corp - 2021 - 2024

    Education
    MSc Data Science - Example University - 2020
    """

    create = client.post(
        "/api/v1/cvs/submit",
        files={"file": ("anna_cv.txt", io.BytesIO(cv_text), "text/plain")},
    )
    assert create.status_code == 200

    filtered = client.get("/api/v1/cvs", params={"skill": "Python", "email": "anna@example.com"})
    assert filtered.status_code == 200
    body = filtered.json()
    assert body["items"]

    export_json = client.get("/api/v1/cvs/export", params={"format": "json", "skill": "Python"})
    assert export_json.status_code == 200
    assert export_json.json()["count"] >= 1

    export_csv = client.get("/api/v1/cvs/export", params={"format": "csv", "skill": "Python"})
    assert export_csv.status_code == 200
    assert "submission_id" in export_csv.text


def test_single_submission_short_and_full_excel_export():
    cv_text = b"""
    Mark Lee
    mark@example.com
    +1 555 999 0000

    Skills
    Python, FastAPI, SQL

    Experience
    Backend Engineer at Sample Co - 2020 - 2025

    Education
    BSc Computer Science - State University - 2019
    """

    create = client.post(
        "/api/v1/cvs/submit",
        files={"file": ("mark_cv.txt", io.BytesIO(cv_text), "text/plain")},
    )
    assert create.status_code == 200
    submission_id = create.json()["submission_id"]

    short_export = client.get(f"/api/v1/cvs/{submission_id}/export", params={"format": "excel", "mode": "short"})
    assert short_export.status_code == 200
    assert short_export.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert len(short_export.content) > 100

    short_wb = load_workbook(io.BytesIO(short_export.content))
    assert short_wb.sheetnames == ["Candidate Profile"]
    ws_short = short_wb["Candidate Profile"]
    assert ws_short["A1"].value == "Candidate Professional Profile"
    assert ws_short.freeze_panes == "A5"

    full_export = client.get(f"/api/v1/cvs/{submission_id}/export", params={"format": "excel", "mode": "full"})
    assert full_export.status_code == 200
    assert full_export.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert len(full_export.content) > 100

    full_wb = load_workbook(io.BytesIO(full_export.content))
    assert full_wb.sheetnames == ["Candidate Profile"]
    ws_full = full_wb["Candidate Profile"]
    assert ws_full["A1"].value == "Candidate Professional Profile"


def test_submission_detail_page_is_formatted():
    cv_text = b"""
    Jane Doe
    jane@example.com
    +1 555 123 4567

    Skills
    Python, Communication

    Experience
    Software Engineer at Demo Inc - 2022 - 2025

    Education
    BSc Software Engineering - Demo University - 2021
    """

    create = client.post(
        "/api/v1/cvs/submit",
        files={"file": ("jane_cv.txt", io.BytesIO(cv_text), "text/plain")},
    )
    assert create.status_code == 200
    submission_id = create.json()["submission_id"]

    detail = client.get(f"/submissions/{submission_id}")
    assert detail.status_code == 200
    assert "Submission Details" in detail.text
    assert "Work Experience" in detail.text
    assert "Education" in detail.text


def test_excel_export_by_single_upload_date_and_date_range():
    cv_text = b"""
    Ron Patel
    ron@example.com
    +1 555 567 9999

    Skills
    Python, ETL
    """

    create = client.post(
        "/api/v1/cvs/submit",
        files={"file": ("ron_cv.txt", io.BytesIO(cv_text), "text/plain")},
    )
    assert create.status_code == 200

    today = datetime.utcnow().date().isoformat()
    future = (datetime.utcnow().date() + timedelta(days=30)).isoformat()

    same_day = client.get(
        "/api/v1/cvs/export",
        params={"format": "excel", "from_date": today, "to_date": today},
    )
    assert same_day.status_code == 200
    assert same_day.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    same_wb = load_workbook(io.BytesIO(same_day.content))
    assert same_wb.sheetnames == ["Summary", "Experience", "Education", "Metadata"]
    assert same_wb["Summary"].freeze_panes == "A3"
    assert same_wb["Summary"].auto_filter.ref is not None

    in_range = client.get(
        "/api/v1/cvs/export",
        params={"format": "excel", "from_date": today, "to_date": future},
    )
    assert in_range.status_code == 200
    assert in_range.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


def test_submissions_page_has_date_export_controls():
    response = client.get("/submissions")
    assert response.status_code == 200
    assert "Download All (Excel)" in response.text
    assert "Download Date (Excel)" in response.text
    assert "Download Range (Excel)" in response.text


def test_clear_all_cvs_button_flow():
    cv_text = b"""
    Alex Kent
    alex@example.com
    Skills
    Python
    """

    create = client.post(
        "/api/v1/cvs/submit",
        files={"file": ("alex_cv.txt", io.BytesIO(cv_text), "text/plain")},
    )
    assert create.status_code == 200

    before = client.get("/api/v1/cvs")
    assert before.status_code == 200
    assert len(before.json()["items"]) >= 1

    clear = client.post("/submissions/clear", follow_redirects=True)
    assert clear.status_code == 200
    assert "Cleared all CV records" in clear.text

    after = client.get("/api/v1/cvs")
    assert after.status_code == 200
    assert after.json()["items"] == []
