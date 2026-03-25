from __future__ import annotations

from pathlib import Path

import pdfplumber


def extract_pdf_text(file_path: Path) -> str:
    chunks: list[str] = []
    with pdfplumber.open(str(file_path)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if text.strip():
                chunks.append(text)
    return "\n".join(chunks).strip()
