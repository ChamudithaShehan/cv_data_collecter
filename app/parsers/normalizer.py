from __future__ import annotations

import re


def normalize_whitespace(text: str) -> str:
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_skill(skill: str) -> str:
    return re.sub(r"\s+", " ", skill).strip().title()


def confidence(found: bool) -> float:
    return 0.9 if found else 0.2
