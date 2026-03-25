from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Any


class ExperienceItem(BaseModel):
    title: str | None = None
    company: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    description: str | None = None


class EducationItem(BaseModel):
    institution: str | None = None
    degree: str | None = None
    year: str | None = None


class ContactInfo(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None


class ParsedCvData(BaseModel):
    contact: ContactInfo
    skills: list[str] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    confidence: dict[str, float] = Field(default_factory=dict)
    raw_text: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class SubmissionResponse(BaseModel):
    submission_id: str
    status: str
    file_name: str
    output_path: str


class GoogleDriveImportRequest(BaseModel):
    folder_url: str = Field(..., title="Google Drive Folder URL", description="Public sharing link or folder ID")


class GoogleDriveImportResponse(BaseModel):
    imported_count: int = Field(default=0, description="Number of CVs successfully imported")
    skipped_count: int = Field(default=0, description="Number of files skipped (already imported)")
    failed_files: list[str] = Field(default_factory=list, description="List of files that failed to import")
    imported_files: list[str] = Field(default_factory=list, description="List of newly imported file names")
    status: str = Field(default="success", description="Import operation status")
