"""Resume text extraction and section parsing."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

SECTION_ALIASES = {
    "summary": ["summary", "professional summary", "profile", "objective", "about me"],
    "skills": ["skills", "technical skills", "core skills", "tech stack"],
    "experience": ["experience", "work experience", "professional experience", "employment", "internships"],
    "projects": ["projects", "personal projects", "academic projects"],
    "education": ["education", "academics", "qualifications"],
    "certifications": ["certifications", "certificates", "certifications & achievements", "achievements"],
    "publications": ["publications", "research", "research & patent", "research & patents", "patents"],
}
_HEADER_LOOKUP = {alias: key for key, aliases in SECTION_ALIASES.items() for alias in aliases}
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"(?:\+\d{1,3}[\s-]?)?\(?\d{3,5}\)?(?:[\s-]?\d{2,5}){1,3}")
_URL_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com)/[\w/-]+", re.I)
_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
_RANGE_RE = re.compile(
    rf"\b({_MONTHS})[a-z]*\.?\s+(\d{{4}})\s*[-–—to]+\s*(?:({_MONTHS})[a-z]*\.?\s+(\d{{4}})|(present|current|now))",
    re.I,
)
_MONTH_NUM = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1
    )
}


class UnsupportedFileError(ValueError):
    pass


def read_resume_file(path: str | Path) -> str:
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"No such file: {p}")
    suffix = p.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(p).pages)
    if suffix == ".docx":
        from docx import Document

        return "\n".join(par.text for par in Document(str(p)).paragraphs)
    if suffix in (".txt", ".md"):
        return p.read_text(encoding="utf-8", errors="replace")
    raise UnsupportedFileError(f"Unsupported file type {suffix}; use .pdf, .docx, .txt or .md")


def split_sections(text: str) -> dict[str, str]:
    """Split on lines that look like section headers (short lines matching a known alias)."""
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in text.splitlines():
        key = line.strip().strip(":").lower()
        if 0 < len(key) <= 40 and key in _HEADER_LOOKUP:
            current = _HEADER_LOOKUP[key]
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def months_of_experience(experience_text: str, today: date | None = None) -> int:
    """Sum the date ranges in the experience section ("Apr 2026 – Oct 2026", "Jan 2024 - Present").

    Ranges in the future are clipped to today. Overlapping ranges are merged so concurrent
    roles are not double counted.
    """
    today = today or date.today()
    now = today.year * 12 + today.month
    spans: list[tuple[int, int]] = []
    for m in _RANGE_RE.finditer(experience_text):
        start = int(m.group(2)) * 12 + _MONTH_NUM[m.group(1).lower()[:3]]
        if m.group(5):
            end = now
        else:
            end = int(m.group(4)) * 12 + _MONTH_NUM[m.group(3).lower()[:3]]
        end = min(end, now)
        if end >= start:
            spans.append((start, end + 1))  # inclusive of the end month
    spans.sort()
    total, cur_start, cur_end = 0, None, None
    for s, e in spans:
        if cur_end is None or s > cur_end:
            if cur_end is not None:
                total += cur_end - cur_start
            cur_start, cur_end = s, e
        else:
            cur_end = max(cur_end, e)
    if cur_end is not None:
        total += cur_end - cur_start
    return total


def contact_info(text: str) -> dict[str, list[str]]:
    return {
        "emails": sorted(set(_EMAIL_RE.findall(text))),
        "phones": sorted({p.strip() for p in _PHONE_RE.findall(text) if sum(c.isdigit() for c in p) >= 10}),
        "links": sorted(set(_URL_RE.findall(text))),
    }
