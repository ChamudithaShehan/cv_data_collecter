"""Google Drive integration using gdown library."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import gdown


def extract_folder_id_from_url(url: str) -> str:
    """Extract Google Drive folder ID from a sharing URL.
    
    Args:
        url: Full Google Drive folder URL or folder ID
        
    Returns:
        Folder ID string
        
    Raises:
        ValueError: If URL format is invalid or folder ID cannot be extracted
    """
    url = url.strip()
    if not url:
        raise ValueError("URL cannot be empty")
    
    # If it's already just a folder ID (no slashes or special chars)
    if not "/" in url and not "?" in url:
        if re.match(r"^[a-zA-Z0-9_-]{20,}$", url):
            return url
    
    # Extract folder ID from URL patterns
    # Pattern 1: https://drive.google.com/drive/folders/FOLDER_ID
    match = re.search(r"/folders/([a-zA-Z0-9_-]+)", url)
    if match:
        return match.group(1)
    
    # Pattern 2: https://drive.google.com/drive/u/0/folders/FOLDER_ID
    match = re.search(r"/folders/([a-zA-Z0-9_-]+)", url)
    if match:
        return match.group(1)
    
    raise ValueError(f"Could not extract folder ID from URL: {url}")


def download_folder_with_gdown(
    folder_url: str,
    temp_dir: Path,
    supported_formats: set[str] | None = None,
) -> list[Path]:
    """Download all files from a Google Drive folder using gdown.
    
    Args:
        folder_url: Google Drive folder URL or folder ID
        temp_dir: Directory to download files to
        supported_formats: File extensions to accept (e.g., {'.pdf', '.docx', '.txt'})
                          If None, accepts all files
        
    Returns:
        List of downloaded file paths filtered by supported formats
        
    Raises:
        ValueError: If folder URL is invalid
        RuntimeError: If download fails
    """
    if supported_formats is None:
        supported_formats = {".pdf", ".docx", ".txt", ".jpg", ".jpeg", ".png"}
    
    # Normalize extensions to lowercase
    supported_formats = {ext.lower() for ext in supported_formats}
    
    # Ensure temp_dir exists
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    # Extract folder ID
    try:
        folder_id = extract_folder_id_from_url(folder_url)
    except ValueError as exc:
        raise ValueError(f"Invalid Google Drive folder URL: {exc}") from exc
    
    # Construct the folder URL in the format gdown expects
    gdown_url = f"https://drive.google.com/drive/folders/{folder_id}"
    
    try:
        # Download folder using gdown
        # quiet=True suppresses verbose output
        gdown.download_folder(
            url=gdown_url,
            output=str(temp_dir),
            quiet=False,
            use_cookies=False,
        )
    except Exception as exc:
        raise RuntimeError(f"Failed to download folder from Google Drive: {exc}") from exc
    
    # Filter files by supported extensions
    downloaded_files: list[Path] = []
    for file_path in temp_dir.rglob("*"):
        if file_path.is_file():
            file_ext = file_path.suffix.lower()
            if file_ext in supported_formats:
                downloaded_files.append(file_path)
    
    return downloaded_files


def calculate_file_sha256(file_path: Path) -> str:
    """Calculate SHA-256 hash for file content."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as file_obj:
        for chunk in iter(lambda: file_obj.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()
