from __future__ import annotations

import re
from typing import Iterable

from app.models.schemas import ContactInfo, EducationItem, ExperienceItem, ParsedCvData
from app.parsers.normalizer import confidence, normalize_skill, normalize_whitespace


EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?){2,4}\d{2,4}")
YEAR_RE = re.compile(r"(?:19|20)\d{2}")
SKILL_SPLIT_RE = re.compile(r"[,|/]")
DATE_RANGE_RE = re.compile(
    r"(?P<start>(?:[A-Za-z]{3,9}\s+)?(?:19|20)\d{2})\s*(?:-|to|–|—)\s*(?P<end>(?:present|current|now|(?:[A-Za-z]{3,9}\s+)?(?:19|20)\d{2}))",
    re.IGNORECASE,
)
DEGREE_RE = re.compile(
    r"\b(b\.?sc|m\.?sc|bachelor|master|ph\.?d|mba|beng|meng|diploma|associate|doctorate)\b",
    re.IGNORECASE,
)

COMMON_SKILLS = {
    "python", "java", "javascript", "typescript", "sql", "postgresql", "mysql", "aws", "azure",
    "docker", "kubernetes", "react", "django", "fastapi", "flask", "git", "linux", "pandas", "numpy",
}

SECTION_HEADERS = {
    "experience": ["experience", "work history", "employment"],
    "education": ["education", "academic"],
    "skills": ["skills", "technical skills", "core competencies"],
    "languages": ["languages"],
    "certifications": ["certifications", "certificates"],
}


def _first_nonempty_line(lines: Iterable[str]) -> str | None:
    for line in lines:
        clean = line.strip()
        if clean:
            return clean
    return None


def _extract_section(lines: list[str], keys: list[str]) -> list[str]:
    start = None
    for idx, line in enumerate(lines):
        low = line.lower().strip(": ")
        if any(key in low for key in keys):
            start = idx + 1
            break

    if start is None:
        return []

    end = len(lines)
    for idx in range(start, len(lines)):
        low = lines[idx].lower().strip(": ")
        if any(any(header in low for header in headers) for headers in SECTION_HEADERS.values()):
            end = idx
            break

    return [line.strip(" -\t") for line in lines[start:end] if line.strip()]


def _normalize_date_token(token: str) -> str:
    clean = re.sub(r"\s+", " ", token.strip())
    if clean.lower() in {"present", "current", "now"}:
        return "Present"
    return clean


def _parse_experience_line(line: str) -> ExperienceItem | None:
    raw = line.strip(" -\t")
    if not raw:
        return None

    start_date = None
    end_date = None
    date_match = DATE_RANGE_RE.search(raw)
    working = raw
    if date_match:
        start_date = _normalize_date_token(date_match.group("start"))
        end_date = _normalize_date_token(date_match.group("end"))
        working = (raw[: date_match.start()] + raw[date_match.end() :]).strip(" -|,;")
    else:
        years = YEAR_RE.findall(raw)
        if years:
            start_date = years[0]
            end_date = years[1] if len(years) > 1 else None
            if len(years) > 1:
                working = working.replace(f"{years[0]} - {years[1]}", "").strip(" -|,;")
            else:
                working = working.replace(years[0], "").strip(" -|,;")

    title = None
    company = None

    if " at " in working.lower():
        parts = re.split(r"\s+at\s+", working, maxsplit=1, flags=re.IGNORECASE)
        if len(parts) == 2:
            title, company = parts[0].strip(), parts[1].strip()
    else:
        split_parts = [part.strip() for part in re.split(r"\s*[|\u2022\-]\s*", working) if part.strip()]
        if len(split_parts) >= 2:
            title, company = split_parts[0], split_parts[1]
        elif split_parts:
            title = split_parts[0]

    if not (title or company or start_date or end_date):
        return None

    return ExperienceItem(
        title=title or working or raw,
        company=company,
        start_date=start_date,
        end_date=end_date,
        description=raw,
    )


def _parse_education_line(line: str) -> EducationItem | None:
    raw = line.strip(" -\t")
    if not raw:
        return None

    year_match = YEAR_RE.search(raw)
    degree_match = DEGREE_RE.search(raw)

    year = year_match.group(0) if year_match else None
    degree = degree_match.group(0) if degree_match else None

    # Parse common formats: "BSc Computer Science - University Name - 2019"
    parts = [part.strip() for part in re.split(r"\s*[|,\-]\s*", raw) if part.strip()]
    institution = None
    if len(parts) >= 2:
        if degree and degree.lower() in parts[0].lower():
            institution = parts[1]
        else:
            institution = parts[-1]
    elif parts:
        institution = parts[0]

    if institution and year and institution == year:
        institution = raw

    if not (institution or degree or year):
        return None

    return EducationItem(
        institution=institution,
        degree=degree,
        year=year,
    )


def parse_cv_text(text: str) -> ParsedCvData:
    normalized = normalize_whitespace(text)
    lines = [line for line in normalized.split("\n")]

    first_line = _first_nonempty_line(lines)
    email_match = EMAIL_RE.search(normalized)
    phone_match = PHONE_RE.search(normalized)

    skills_section = _extract_section(lines, SECTION_HEADERS["skills"])
    extracted_skills: list[str] = []
    for line in skills_section:
        parts = [normalize_skill(part) for part in SKILL_SPLIT_RE.split(line) if part.strip()]
        extracted_skills.extend(parts)

    if not extracted_skills:
        low_text = normalized.lower()
        extracted_skills = sorted({normalize_skill(s) for s in COMMON_SKILLS if s in low_text})

    exp_section = _extract_section(lines, SECTION_HEADERS["experience"])
    experience: list[ExperienceItem] = []
    for line in exp_section[:20]:
        parsed_line = _parse_experience_line(line)
        if parsed_line:
            experience.append(parsed_line)

    education_section = _extract_section(lines, SECTION_HEADERS["education"])
    education: list[EducationItem] = []
    for line in education_section[:12]:
        parsed_line = _parse_education_line(line)
        if parsed_line:
            education.append(parsed_line)

    languages = _extract_section(lines, SECTION_HEADERS["languages"])
    certifications = _extract_section(lines, SECTION_HEADERS["certifications"])

    warnings: list[str] = []
    if not email_match:
        warnings.append("No email found")
    if not phone_match:
        warnings.append("No phone number found")
    if not extracted_skills:
        warnings.append("Skills section not found or empty")

    return ParsedCvData(
        contact=ContactInfo(
            name=first_line,
            email=email_match.group(0) if email_match else None,
            phone=phone_match.group(0) if phone_match else None,
        ),
        skills=sorted(set(extracted_skills)),
        experience=experience,
        education=education,
        languages=languages,
        certifications=certifications,
        warnings=warnings,
        confidence={
            "contact": confidence(bool(email_match or phone_match)),
            "skills": confidence(bool(extracted_skills)),
            "experience": confidence(bool(experience)),
            "education": confidence(bool(education)),
            "overall": round((
                confidence(bool(email_match or phone_match))
                + confidence(bool(extracted_skills))
                + confidence(bool(experience))
                + confidence(bool(education))
            ) / 4.0, 2),
        },
        raw_text=normalized,
        metadata={},
    )
