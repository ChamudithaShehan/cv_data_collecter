from __future__ import annotations

from pathlib import Path


def extract_text_file(file_path: Path) -> str:
    content = file_path.read_text(encoding="utf-8", errors="replace")
    return content.strip()
