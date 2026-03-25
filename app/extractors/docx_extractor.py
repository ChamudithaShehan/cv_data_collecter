from __future__ import annotations

from pathlib import Path

from docx import Document


def extract_docx_text(file_path: Path) -> str:
    document = Document(str(file_path))
    lines = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
    return "\n".join(lines).strip()
