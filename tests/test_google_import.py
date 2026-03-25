"""Tests for Google Drive CV import functionality."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models.schemas import ContactInfo, ParsedCvData
from app.services.google_drive import calculate_file_sha256
from app.storage.json_store import get_imported_file_hashes, get_imported_file_names


@pytest.fixture
def client():
    """FastAPI test client."""
    return TestClient(app)


class TestFolderIdExtraction:
    """Test Google Drive folder ID extraction."""

    def test_extract_folder_id_from_full_url(self):
        """Extract folder ID from standard Google Drive folder URL."""
        from app.services.google_drive import extract_folder_id_from_url

        url = "https://drive.google.com/drive/folders/1aBcDeFgHiJkLmNoPqRsTuVwXyZ12345"
        folder_id = extract_folder_id_from_url(url)
        assert folder_id == "1aBcDeFgHiJkLmNoPqRsTuVwXyZ12345"

    def test_extract_folder_id_from_url_with_user_path(self):
        """Extract folder ID from URL with /u/0/ path."""
        from app.services.google_drive import extract_folder_id_from_url

        url = "https://drive.google.com/drive/u/0/folders/1aBcDeFgHiJkLmNoPqRsTuVwXyZ12345"
        folder_id = extract_folder_id_from_url(url)
        assert folder_id == "1aBcDeFgHiJkLmNoPqRsTuVwXyZ12345"

    def test_extract_folder_id_from_bare_id(self):
        """Accept bare folder ID without URL."""
        from app.services.google_drive import extract_folder_id_from_url

        folder_id = "1aBcDeFgHiJkLmNoPqRsTuVwXyZ12345"
        result = extract_folder_id_from_url(folder_id)
        assert result == folder_id

    def test_reject_invalid_url_format(self):
        """Reject invalid URL formats."""
        from app.services.google_drive import extract_folder_id_from_url

        with pytest.raises(ValueError, match="Could not extract folder ID"):
            extract_folder_id_from_url("https://example.com/invalid")

    def test_reject_empty_url(self):
        """Reject empty URL."""
        from app.services.google_drive import extract_folder_id_from_url

        with pytest.raises(ValueError, match="URL cannot be empty"):
            extract_folder_id_from_url("")


class TestImportEndpoint:
    """Test the /api/v1/cvs/import-from-drive endpoint."""

    def test_import_endpoint_invalid_url(self, client):
        """Endpoint returns 400 for invalid folder URL."""
        response = client.post(
            "/api/v1/cvs/import-from-drive",
            json={"folder_url": "https://invalid.com/path"},
        )
        assert response.status_code == 400
        assert "Invalid folder URL" in response.json()["detail"]

    @patch("app.api.routes.download_folder_with_gdown")
    def test_import_no_files(self, mock_download, client):
        """Endpoint handles empty folder download."""
        mock_download.return_value = []

        response = client.post(
            "/api/v1/cvs/import-from-drive",
            json={"folder_url": "https://drive.google.com/drive/folders/1abc123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["imported_count"] == 0
        assert data["skipped_count"] == 0
        assert data["status"] == "no_new_files"

    @patch("app.api.routes.download_folder_with_gdown")
    @patch("app.api.routes.extract_text_from_file")
    @patch("app.api.routes.move_to_archive")
    @patch("app.api.routes.parse_cv_text")
    def test_import_single_file_success(
        self,
        mock_parse,
        mock_archive,
        mock_extract,
        mock_download,
        client,
        tmp_path,
    ):
        """Endpoint successfully imports a single CV file."""
        # Setup mocks
        test_file = tmp_path / "test.pdf"
        test_file.write_text("dummy pdf content")
        mock_download.return_value = [test_file]

        mock_extract.return_value = ("extracted text", [], {"test": "metadata"})
        mock_archive.return_value = tmp_path / "archived.pdf"

        parsed_data = ParsedCvData(
            contact=ContactInfo(name="John Doe", email="john@example.com", phone="555-1234"),
            skills=["Python", "FastAPI"],
            experience=[],
            education=[],
            languages=[],
            certifications=[],
            confidence={"name": 0.9},
            raw_text="test",
            metadata={},
        )
        mock_parse.return_value = parsed_data

        response = client.post(
            "/api/v1/cvs/import-from-drive",
            json={"folder_url": "https://drive.google.com/drive/folders/1abc123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["imported_count"] == 1
        assert data["skipped_count"] == 0
        assert "test.pdf" in data["imported_files"]
        assert len(data["failed_files"]) == 0

    @patch("app.api.routes.download_folder_with_gdown")
    def test_import_duplicate_file_skipped(self, mock_download, client, tmp_path):
        """Endpoint skips files that were already imported."""
        # First, manually create an index entry with a previously imported file
        from app.storage.json_store import _write_index

        test_file_path = tmp_path / "test_cv.pdf"
        test_file_path.write_text("dummy")

        # Create index entry with google_drive_file_name
        _write_index([
            {
                "submission_id": "existing-123",
                "created_at": "2026-03-25T10:00:00Z",
                "file_name": "test_cv.pdf",
                "email": "john@example.com",
                "skills": ["python"],
                "output_path": "/data/submissions/existing-123.json",
                "archived_file_path": "/archive/test_cv.pdf",
                "google_drive_file_name": "test_cv.pdf",  # This is the key!
            }
        ])

        # Mock gdown to return the same file
        mock_download.return_value = [test_file_path]

        response = client.post(
            "/api/v1/cvs/import-from-drive",
            json={"folder_url": "https://drive.google.com/drive/folders/1abc123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["imported_count"] == 0
        assert data["skipped_count"] == 1
        assert len(data["imported_files"]) == 0


class TestDeduplication:
    """Test file deduplication logic."""

    def test_get_imported_file_names_empty_index(self, isolate_storage):
        """get_imported_file_names returns empty set for no imports."""
        imported = get_imported_file_names()
        assert imported == set()

    def test_get_imported_file_names_with_entries(self, isolate_storage):
        """get_imported_file_names returns previously imported file names."""
        from app.storage.json_store import _write_index

        _write_index([
            {
                "submission_id": "sub-1",
                "created_at": "2026-03-25T10:00:00Z",
                "file_name": "cv1.pdf",
                "email": "user1@example.com",
                "skills": ["python"],
                "output_path": "/data/submissions/sub-1.json",
                "archived_file_path": "/archive/cv1.pdf",
                "google_drive_file_name": "cv1.pdf",
            },
            {
                "submission_id": "sub-2",
                "created_at": "2026-03-25T11:00:00Z",
                "file_name": "cv2.pdf",
                "email": "user2@example.com",
                "skills": ["javascript"],
                "output_path": "/data/submissions/sub-2.json",
                "archived_file_path": "/archive/cv2.pdf",
                "google_drive_file_name": "cv2.pdf",
            },
            {
                "submission_id": "sub-3",
                "created_at": "2026-03-25T12:00:00Z",
                "file_name": "cv3.pdf",
                "email": "user3@example.com",
                "skills": ["golang"],
                "output_path": "/data/submissions/sub-3.json",
                "archived_file_path": "/archive/cv3.pdf",
                # No google_drive_file_name - regular upload
            },
        ])

        imported = get_imported_file_names()
        assert imported == {"cv1.pdf", "cv2.pdf"}
        assert "cv3.pdf" not in imported  # Regular upload, not from Drive

    def test_get_imported_file_hashes_with_entries(self, isolate_storage):
        """get_imported_file_hashes returns hashes from Drive imports only."""
        from app.storage.json_store import _write_index

        _write_index([
            {
                "submission_id": "sub-h1",
                "created_at": "2026-03-25T10:00:00Z",
                "file_name": "cv1.pdf",
                "google_drive_file_hash": "abc123",
            },
            {
                "submission_id": "sub-h2",
                "created_at": "2026-03-25T11:00:00Z",
                "file_name": "cv2.pdf",
                "google_drive_file_hash": "def456",
            },
            {
                "submission_id": "sub-h3",
                "created_at": "2026-03-25T12:00:00Z",
                "file_name": "cv3.pdf",
            },
        ])

        imported_hashes = get_imported_file_hashes()
        assert imported_hashes == {"abc123", "def456"}


class TestImportMetadata:
    """Test that imported files are properly marked with Google Drive metadata."""

    @patch("app.api.routes.download_folder_with_gdown")
    @patch("app.api.routes.extract_text_from_file")
    @patch("app.api.routes.move_to_archive")
    @patch("app.api.routes.parse_cv_text")
    def test_import_stores_drive_metadata(
        self,
        mock_parse,
        mock_archive,
        mock_extract,
        mock_download,
        client,
        tmp_path,
        isolate_storage,
    ):
        """Imported submissions store google_drive_file_name in index."""
        test_file = tmp_path / "drive_cv.pdf"
        test_file.write_text("dummy")
        mock_download.return_value = [test_file]

        mock_extract.return_value = ("text", [], {"test": "meta"})
        mock_archive.return_value = tmp_path / "archived.pdf"

        parsed_data = ParsedCvData(
            contact=ContactInfo(name="Drive User", email="drive@example.com"),
            skills=["skill1"],
            experience=[],
            education=[],
            languages=[],
            certifications=[],
            confidence={},
            raw_text="test",
            metadata={},
        )
        mock_parse.return_value = parsed_data

        response = client.post(
            "/api/v1/cvs/import-from-drive",
            json={"folder_url": "https://drive.google.com/drive/folders/1abc123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["imported_count"] == 1

        # Verify the index entry contains google_drive_file_name
        imported = get_imported_file_names()
        assert "drive_cv.pdf" in imported

        imported_hashes = get_imported_file_hashes()
        assert len(imported_hashes) == 1

    @patch("app.api.routes.download_folder_with_gdown")
    @patch("app.api.routes.extract_text_from_file")
    @patch("app.api.routes.move_to_archive")
    @patch("app.api.routes.parse_cv_text")
    def test_hash_dedup_skips_renamed_file_same_content(
        self,
        mock_parse,
        mock_archive,
        mock_extract,
        mock_download,
        client,
        tmp_path,
    ):
        """Renamed files with identical bytes are skipped by content hash."""
        from app.storage.json_store import _write_index

        first = tmp_path / "first_name.pdf"
        second = tmp_path / "renamed_copy.pdf"
        content = b"same-cv-content"
        first.write_bytes(content)
        second.write_bytes(content)
        existing_hash = calculate_file_sha256(first)

        _write_index([
            {
                "submission_id": "existing-hash",
                "created_at": "2026-03-25T10:00:00Z",
                "file_name": "first_name.pdf",
                "google_drive_file_name": "first_name.pdf",
                "google_drive_file_hash": existing_hash,
                "imported_from": "google_drive",
                "imported_at": "2026-03-25T10:00:00Z",
            }
        ])

        mock_download.return_value = [second]
        mock_extract.return_value = ("text", [], {})
        mock_archive.return_value = tmp_path / "archived.pdf"
        mock_parse.return_value = ParsedCvData(
            contact=ContactInfo(name="Any", email="any@example.com"),
            skills=[],
            experience=[],
            education=[],
            languages=[],
            certifications=[],
            confidence={},
            raw_text="",
            metadata={},
        )

        response = client.post(
            "/api/v1/cvs/import-from-drive",
            json={"folder_url": "https://drive.google.com/drive/folders/1abc123"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["imported_count"] == 0
        assert data["skipped_count"] == 1


class TestEndToEndImport:
    """End-to-end import workflow tests."""

    @patch("app.api.routes.download_folder_with_gdown")
    @patch("app.api.routes.extract_text_from_file")
    @patch("app.api.routes.move_to_archive")
    @patch("app.api.routes.parse_cv_text")
    def test_import_shows_in_submissions_list(
        self,
        mock_parse,
        mock_archive,
        mock_extract,
        mock_download,
        client,
        tmp_path,
        isolate_storage,
    ):
        """Imported CVs appear in the submissions list."""
        test_file = tmp_path / "imported.pdf"
        test_file.write_text("dummy")
        mock_download.return_value = [test_file]

        mock_extract.return_value = ("text", [], {})
        mock_archive.return_value = tmp_path / "archived.pdf"

        parsed_data = ParsedCvData(
            contact=ContactInfo(name="Imported User", email="imported@example.com"),
            skills=["C++"],
            experience=[],
            education=[],
            languages=[],
            certifications=[],
            confidence={},
            raw_text="test",
            metadata={},
        )
        mock_parse.return_value = parsed_data

        # Perform import
        import_response = client.post(
            "/api/v1/cvs/import-from-drive",
            json={"folder_url": "https://drive.google.com/drive/folders/1abc123"},
        )
        assert import_response.status_code == 200

        # Check submissions list
        list_response = client.get("/api/v1/cvs")
        assert list_response.status_code == 200
        items = list_response.json()["items"]
        assert len(items) > 0
        # Most recent should be the imported file
        assert items[0]["file_name"] == "imported.pdf"
        assert items[0]["email"] == "imported@example.com"
