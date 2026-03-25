"""Shared pytest fixtures for all tests."""

import pytest

import app.storage.json_store as json_store
import app.services.ingestion as ingestion


@pytest.fixture(autouse=True)
def isolate_storage(tmp_path, monkeypatch):
    """Isolate storage operations to temporary directory for each test."""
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
