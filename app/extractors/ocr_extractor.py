from __future__ import annotations

from pathlib import Path

from PIL import Image
from pdf2image import convert_from_path
import pytesseract


def extract_image_text(file_path: Path) -> str:
    image = Image.open(str(file_path))
    text = pytesseract.image_to_string(image)
    return text.strip()


def extract_pdf_with_ocr(file_path: Path, max_pages: int = 3) -> str:
    pages = convert_from_path(str(file_path), first_page=1, last_page=max_pages)
    chunks: list[str] = []
    for page in pages:
        chunks.append(pytesseract.image_to_string(page))
    return "\n".join(chunks).strip()
