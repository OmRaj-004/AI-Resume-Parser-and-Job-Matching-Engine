"""
Resume parsing: document text extraction and structured field extraction.

Handles PDF, DOCX and TXT. Extraction degrades gracefully - if a specialised
parser is missing or a document is malformed, a readable error is raised that
the API turns into a 4xx response rather than a 500.
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from . import skill_taxonomy as taxonomy

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------


class DocumentParseError(Exception):
    """Raised when a document cannot be read or contains no usable text."""


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------


@dataclass
class ExperienceEntry:
    title: str = ""
    company: str = ""
    start: Optional[str] = None
    end: Optional[str] = None
    duration_years: float = 0.0
    description: str = ""


@dataclass
class EducationEntry:
    degree: str = ""
    institution: str = ""
    year: Optional[str] = None
    field_of_study: str = ""


@dataclass
class ParsedResume:
    filename: str = ""
    raw_text: str = ""
    word_count: int = 0
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    links: List[str] = field(default_factory=list)
    location: Optional[str] = None
    summary: str = ""
    skills: List[str] = field(default_factory=list)
    skill_display: List[str] = field(default_factory=list)
    skills_by_category: Dict[str, List[str]] = field(default_factory=dict)
    experience: List[ExperienceEntry] = field(default_factory=list)
    total_experience_years: float = 0.0
    highest_education_level: int = 0
    education_label: str = ""
    education: List[EducationEntry] = field(default_factory=list)
    certifications: List[str] = field(default_factory=list)
    sections_found: List[str] = field(default_factory=list)
    parser_backend: str = ""

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["experience"] = [asdict(entry) for entry in self.experience]
        data["education"] = [asdict(entry) for entry in self.education]
        return data


# --------------------------------------------------------------------------
# 1. Document text extraction
# --------------------------------------------------------------------------


def extract_text(data: bytes, filename: str) -> Tuple[str, str]:
    """
    Return ``(text, backend_name)`` for raw file bytes.

    ``backend_name`` records which library actually performed the extraction.
    """
    if not data:
        raise DocumentParseError("Uploaded file is empty.")

    extension = _extension(filename)

    if extension == ".pdf":
        return _extract_pdf(data)
    if extension == ".docx":
        return _extract_docx(data)
    if extension == ".txt":
        return _decode_text(data), "plain-text"

    raise DocumentParseError(
        f"Unsupported file type '{extension}'. Allowed: PDF, DOCX, TXT."
    )


def _extension(filename: str) -> str:
    if "." not in filename:
        return ""
    return "." + filename.rsplit(".", 1)[1].lower()


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _extract_pdf(data: bytes) -> Tuple[str, str]:
    """Extract PDF text with pypdf, falling back to pdfminer.six."""
    text = ""

    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        if getattr(reader, "is_encrypted", False):
            try:
                reader.decrypt("")
            except Exception as exc:
                raise DocumentParseError(
                    "This PDF is password protected. Please upload an unlocked copy."
                ) from exc

        pages = []
        for page in reader.pages:
            pages.append(page.extract_text() or "")
        text = "\n".join(pages)
        backend = "pypdf"
    except DocumentParseError:
        raise
    except ImportError:
        text, backend = "", ""
    except Exception as exc:
        logger.warning("pypdf extraction failed: %s", exc)
        text, backend = "", ""

    if len(_clean_text(text)) < 40:
        # Try pdfminer as a second opinion before giving up.
        try:
            from pdfminer.high_level import extract_text as pdfminer_extract

            alternative = pdfminer_extract(io.BytesIO(data)) or ""
            if len(_clean_text(alternative)) > len(_clean_text(text)):
                return alternative, "pdfminer.six"
        except ImportError:
            logger.warning(
                "Install pypdf or pdfminer.six for reliable PDF text extraction."
            )
        except Exception as exc:
            logger.warning("pdfminer extraction failed: %s", exc)

    if not text and not backend:
        raise DocumentParseError(
            "Could not read this PDF. It may be a scanned image, which requires "
            "OCR. Please upload a text-based PDF, DOCX or TXT file."
        )

    cleaned = _clean_text(text)
    if not cleaned:
        raise DocumentParseError(
            "No selectable text found in this PDF. Scanned images need OCR."
        )
    return cleaned, backend or "pypdf"


def _extract_docx(data: bytes) -> Tuple[str, str]:
    try:
        import docx
    except ImportError as exc:
        raise DocumentParseError(
            "python-docx is not installed. Run: pip install python-docx"
        ) from exc

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentParseError(f"Could not read this DOCX file: {exc}") from exc

    blocks: List[str] = [paragraph.text for paragraph in document.paragraphs]

    # Tables frequently hold the skills or education data in real resumes.
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                blocks.append(" | ".join(cells))

    cleaned = _clean_text("\n".join(blocks))
    if not cleaned:
        raise DocumentParseError("This DOCX file contains no readable text.")
    return cleaned, "python-docx"


def _clean_text(text: str) -> str:
    if not text:
        return ""
    # Normalise line endings and non-breaking spaces.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ").replace("\ufb01", "fi").replace("\ufb02", "fl")
    # Collapse runs of spaces but keep line structure (headings matter).
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# --------------------------------------------------------------------------
# 2. Section splitting
# --------------------------------------------------------------------------

SECTION_ALIASES: Dict[str, List[str]] = {
    "summary": ["summary", "profile", "objective", "about me", "about",
                "personal statement", "professional summary", "career summary",
                "executive summary", "personal profile", "overview"],
    "skills": ["skills", "technical skills", "core competencies", "competencies",
               "technologies", "tech stack", "expertise", "key skills",
               "technical proficiencies", "tools", "core skills"],
    "experience": ["experience", "work experience", "employment", "employment history",
                   "professional experience", "career history", "work history",
                   "professional background", "relevant experience"],
    "education": ["education", "academic background", "academics", "qualifications",
                  "educational background", "academic qualifications", "education & training"],
    "certifications": ["certifications", "certificates", "licenses", "licences",
                       "credentials", "awards", "honors", "honours", "achievements",
                       "certifications & awards"],
    "projects": ["projects", "personal projects", "selected projects", "portfolio"],
    "contact": ["contact", "contact information", "contact details", "personal details"],
}

# Recognise bullet noise and common column-layout headers.
_SECTION_NOISE = re.compile(
    r"^(page\s*\d+|\d+\s*/\s*\d+|curriculum vitae|resume)$", re.IGNORECASE
)


def _match_section_heading(cleaned: str) -> Optional[str]:
    """
    Map a normalised heading line to a section name.

    Longest alias wins so ``"technical skills"`` beats ``"skills"``. Whole-word
    containment handles real-world headings such as ``"PROFESSIONAL SUMMARY"``
    or ``"SKILLS & TOOLS"`` that are not exact matches.
    """
    best_section: Optional[str] = None
    best_length = 0

    for section, aliases in SECTION_ALIASES.items():
        for alias in aliases:
            if len(alias) <= best_length:
                continue
            if cleaned == alias:
                return section  # exact match: nothing can beat this
            if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", cleaned):
                best_section = section
                best_length = len(alias)

    return best_section


def split_sections(text: str) -> Tuple[Dict[str, str], List[str]]:
    """
    Split resume text into named sections.

    Returns ``({section_name: text}, sections_found)``. Text before the first
    recognised heading is stored under ``"header"``.
    """
    lines = text.split("\n")
    sections: Dict[str, List[str]] = {}
    current = "header"
    sections[current] = []

    # A heading is short, and either all-caps or title case, and matches alias.
    for line in lines:
        stripped = line.strip()
        if not stripped:
            sections[current].append("")
            continue

        match_length = len(stripped) <= 60
        cleaned = re.sub(r"[^a-zA-Z& ]", "", stripped).strip().lower()
        cleaned = re.sub(r"\s+", " ", cleaned)

        matched_section = _match_section_heading(cleaned) if (match_length and cleaned) else None

        if matched_section and not _SECTION_NOISE.match(stripped):
            current = matched_section
            sections[current] = []
            continue

        sections[current].append(stripped)

    result = {
        name: "\n".join(body).strip()
        for name, body in sections.items()
        if "\n".join(body).strip()
    }
    return result, [name for name in result if name != "header"]


# --------------------------------------------------------------------------
# 3. Field extraction
# --------------------------------------------------------------------------

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(
    r"(?:(?:\+|00)\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?\d{3}[\s.-]?\d{3,4}[\s.-]?\d{0,4}"
)
_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:linkedin\.com/[A-Za-z0-9\-_/%.]+|github\.com/[A-Za-z0-9\-_/%.]+)",
    re.IGNORECASE,
)

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "june": 6, "july": 7,
    "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}

_DATE_RANGE_RE = re.compile(
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*'?\d{2,4}"
    r"|\d{1,2}/\d{4}|\d{4})\s*(?:-|–|—|to|until)\s*"
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*'?\d{2,4}"
    r"|\d{1,2}/\d{4}|\d{4}|present|current|now|ongoing)",
    re.IGNORECASE,
)

_YEARS_EXPERIENCE_RE = re.compile(
    r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b(?:\s+of)?\s*(?:professional\s+|industry\s+|relevant\s+|hands[- ]on\s+|work\s+)?experience",
    re.IGNORECASE,
)

_BULLET_RE = re.compile(r"^\s*(?:[-*•▪●·‣⁃]|[\u2022\u2023\u25AA])\s*|\s*\|\s*")


def extract_name(text: str) -> Optional[str]:
    """
    Guess the candidate name from the first meaningful lines.

    Strategy, in order of reliability:

    1. The first line, if it looks like a name. Resumes almost always lead with
       the candidate's name, and this avoids NER mistakes entirely.
    2. spaCy PERSON entities restricted to the header block.
    3. The first line that looks like a name.
    """
    lines = [line.strip() for line in text.split("\n") if line.strip()][:8]
    if not lines:
        return None

    # --- 1. First line -------------------------------------------------
    first = _clean_name_candidate(lines[0])
    if first and _looks_like_name(first):
        return first

    # --- 2. spaCy NER over the header ----------------------------------
    nlp = _safe_spacy()
    if nlp is not None:
        header_lines = lines[:3]
        doc = nlp("\n".join(header_lines))
        for entity in doc.ents:
            if entity.label_ != "PERSON":
                continue
            candidate = _clean_name_candidate(entity.text)
            if candidate and _looks_like_name(candidate):
                return candidate

    # --- 3. Any early line that looks like a name ----------------------
    for line in lines:
        candidate = _clean_name_candidate(line)
        if candidate and _looks_like_name(candidate):
            return candidate

    return None


def _clean_name_candidate(raw: str) -> str:
    """
    Strip contact noise from a possible name span.

    NER routinely merges a name with the contact line beneath it, and two-column
    layouts put the name in a pipe-delimited cell.
    """
    value = (raw or "").strip().split("\n")[0].strip()
    # Take only the first pipe/tab-delimited or multi-space-delimited cell.
    value = re.split(r"\s*[|·•\t]\s*|\s{2,}", value)[0].strip()
    value = re.sub(r"[\w.+-]+@[\w.-]+", "", value)
    value = re.sub(r"https?://\S+|www\.\S+", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\+?\d[\d\s().-]{6,}", "", value)
    value = re.sub(r"\b(?:linkedin|github)\b.*$", "", value, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", value).strip(" |-·,;.")


def _looks_like_name(line: str) -> bool:
    if not line or len(line) > 60:
        return False
    if any(ch.isdigit() for ch in line) or "@" in line or "http" in line.lower():
        return False
    words = line.split()
    if not 1 < len(words) < 6:
        return False

    cleaned = re.sub(r"[^a-z ]", "", line.lower()).strip()
    if _SECTION_NOISE.match(line):
        return False
    # "PROFESSIONAL SUMMARY" is a heading, not a person.
    if _match_section_heading(cleaned):
        return False

    # Every word should start with an uppercase letter.
    return all(word[:1].isupper() for word in words if word)


def extract_email(text: str) -> Optional[str]:
    match = _EMAIL_RE.search(text)
    return match.group(0) if match else None


def extract_phone(text: str) -> Optional[str]:
    for match in _PHONE_RE.finditer(text):
        candidate = match.group(0).strip()
        digits = re.sub(r"\D", "", candidate)
        # Require a plausible international/national phone length.
        if 9 <= len(digits) <= 15:
            return candidate
    return None


def extract_links(text: str) -> List[str]:
    seen: List[str] = []
    for match in _URL_RE.finditer(text):
        url = match.group(0)
        if url.startswith("http"):
            url = "https://" + url
        else:
            url = "https://" + url
        if url not in seen:
            seen.append(url)
    return seen


def extract_location(text: str) -> Optional[str]:
    """Find a location from a contact line: "City, ST" or "City, Country"."""
    patterns = [
        re.compile(r"\b([A-Z][a-zA-Z.\-]+(?: [A-Z][a-zA-Z.\-]+)?),\s*([A-Z]{2,3})\b"),
        re.compile(r"\b([A-Z][a-zA-Z.\-]+(?: [A-Z][a-zA-Z.\-]+)?),\s*([A-Z][a-zA-Z.\-]{2,})\b"),
    ]
    lines = [line for line in text.split("\n") if line.strip()][:12]
    for line in lines:
        for pattern in patterns:
            match = pattern.search(line.strip())
            if match:
                return f"{match.group(1)}, {match.group(2)}"
    return None


def extract_skills(text: str) -> Tuple[List[str], Dict[str, List[str]]]:
    """Return ``(canonical_skills, skills_grouped_by_category)``."""
    found = taxonomy.extract_skills(text)
    grouped: Dict[str, List[str]] = {}
    for skill in found:
        grouped.setdefault(taxonomy.category_of(skill), []).append(
            taxonomy.display_name(skill)
        )
    return found, grouped


def extract_experience_years(text: str) -> float:
    """
    Estimate total years of experience.

    Preference order: explicit "X years of experience" statement, then the sum
    of non-overlapping date ranges found in the document, capped at 50 years.
    """
    explicit = _YEARS_EXPERIENCE_RE.search(text)
    if explicit:
        return min(float(explicit.group(1)), 50.0)

    ranges = list(_DATE_RANGE_RE.finditer(text))
    if not ranges:
        return 0.0

    intervals = []
    for match in ranges:
        start = _parse_date(match.group(1))
        end = _parse_date(match.group(2))
        if start and end and end > start:
            intervals.append((start, end))

    intervals.sort()
    total_days = 0
    current_start, current_end = None, None
    for start, end in intervals:
        if current_start is None:
            current_start, current_end = start, end
        elif start <= current_end:
            current_end = max(current_end, end)
        else:
            total_days += (current_end - current_start).days
            current_start, current_end = start, end
    if current_start is not None and current_end is not None:
        total_days += (current_end - current_start).days

    return round(min(total_days / 365.25, 50.0), 1)


def _parse_date(token: str) -> Optional[date]:
    if not token:
        return None
    token = token.strip().lower().rstrip(".")

    if token in {"present", "current", "now", "ongoing"}:
        return date.today()

    # "Jan 2020" / "January 2020"
    match = re.match(r"([a-z]+)\.?\s*'?(\d{2,4})", token)
    if match and match.group(1) in _MONTHS:
        year = int(match.group(2))
        year = year + 2000 if year < 100 else year
        try:
            return date(year, _MONTHS[match.group(1)], 1)
        except ValueError:
            return None

    # "2020" alone -> treat as January
    if re.fullmatch(r"\d{4}", token):
        year = int(token)
        if 1950 <= year <= date.today().year + 1:
            return date(year, 1, 1)
        return None

    # "01/2020"
    match = re.fullmatch(r"(\d{1,2})/(\d{4})", token)
    if match:
        month, year = int(match.group(1)), int(match.group(2))
        if 1 <= month <= 12 and 1950 <= year <= date.today().year + 1:
            return date(year, month, 1)
    return None


def _parse_experience_section(section_text: str) -> List[ExperienceEntry]:
    """Split the experience section into entries, one per date range."""
    entries: List[ExperienceEntry] = []
    if not section_text:
        return entries

    # Work top-down: each date range begins a new entry.
    matches = list(_DATE_RANGE_RE.finditer(section_text))
    if not matches:
        return entries

    for index, match in enumerate(matches):
        body_start = match.end()
        body_end = matches[index + 1].start() if index + 1 < len(matches) else len(section_text)
        body = section_text[body_start:body_end].strip()
        heading = section_text[: match.start()].strip().split("\n")[-1].strip()

        title, company = _split_title_company(heading)
        if not title:
            # Fall back to the first non-bullet line of the body.
            for line in body.split("\n"):
                candidate = _BULLET_RE.sub("", line).strip()
                if candidate and len(candidate) < 90:
                    title, company = _split_title_company(candidate)
                    if title:
                        break

        # Preserve line breaks: downstream analysis (bullet quality, metrics,
        # action verbs) needs individual bullets, not one merged paragraph.
        description = "\n".join(
            _BULLET_RE.sub("", line).strip()
            for line in body.split("\n")
            if _BULLET_RE.sub("", line).strip()
        )

        start = _parse_date(match.group(1))
        end = _parse_date(match.group(2))
        duration = 0.0
        if start and end and end > start:
            duration = round(min((end - start).days / 365.25, 50.0), 1)

        entries.append(
            ExperienceEntry(
                title=title,
                company=company,
                start=match.group(1).strip(),
                end=match.group(2).strip(),
                duration_years=duration,
                description=description[:1200],
            )
        )

    return entries


_TITLE_COMPANY_SEPARATORS = re.compile(r"\s+(?:at|@|[-–—|,/])\s+|\s{2,}")


def _split_title_company(heading: str) -> Tuple[str, str]:
    if not heading:
        return "", ""
    parts = [part.strip() for part in _TITLE_COMPANY_SEPARATORS.split(heading) if part.strip()]
    parts = [part for part in parts if len(part) < 80]
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], parts[1]


def _parse_education_section(section_text: str) -> List[EducationEntry]:
    entries: List[EducationEntry] = []
    if not section_text:
        return entries

    for line in section_text.split("\n"):
        cleaned = _BULLET_RE.sub("", line).strip()
        if not cleaned or len(cleaned) < 4:
            continue

        year_match = re.search(r"\b(19|20)\d{2}\b", cleaned)
        year = year_match.group(0) if year_match else None

        remainder = re.sub(r"\b(19|20)\d{2}\b", "", cleaned).strip(" ,|-")
        pieces = [piece.strip() for piece in re.split(r"[,|]|\s{2,}", remainder) if piece.strip()]

        degree = ""
        institution = ""
        for piece in pieces:
            if not degree and taxonomy.education_level(piece) >= 2:
                degree = piece
            elif not institution and re.search(r"\b(university|college|institute|school|academy)\b", piece, re.IGNORECASE):
                institution = piece
            elif not degree:
                degree = piece

        entries.append(EducationEntry(degree=degree[:120], institution=institution[:120], year=year))
        if len(entries) >= 6:
            break

    return entries


_CERTIFICATION_PATTERNS = [
    r"\b(aws|azure|google cloud|gcp|microsoft)\s+(certified|certification|associate|professional)",
    r"\b(certified|certificate|certification)\b[^,\n]{0,60}",
    r"\b(AWS|Azure|GCP|Oracle|Microsoft|Cisco|CompTIA|Scrum|Kubernetes|Terraform)\s+[A-Z]{2,}[\w\-]*",
    r"\bPMP\b|\bCKA\b|\bCKAD\b|\bAWS SAA\b|\bAWS SAP\b|\bAZ-\d{3}\b|\bCPA\b|\bCFA\b",
    r"\b(Terraform Certified|Kubernetes Certified|Google Cloud Professional)",
]


def extract_certifications(text: str) -> List[str]:
    """Pull certification names out of the document."""
    found: List[str] = []
    seen = set()

    cert_section = ""
    sections, _ = split_sections(text)
    cert_section = sections.get("certifications", "") or sections.get("skills", "")

    search_space = cert_section if len(cert_section) > 20 else text

    for pattern in _CERTIFICATION_PATTERNS:
        for match in re.finditer(pattern, search_space, re.IGNORECASE):
            value = re.sub(r"\s+", " ", match.group(0)).strip(" .,-")
            if 3 < len(value) < 90:
                key = value.lower()
                if key not in seen:
                    seen.add(key)
                    found.append(value)

    return found[:15]


def _safe_spacy():
    try:
        from . import semantic

        return semantic.get_spacy()
    except Exception as exc:  # pragma: no cover
        logger.debug("spaCy unavailable: %s", exc)
        return None


# --------------------------------------------------------------------------
# 4. Public entry point
# --------------------------------------------------------------------------


def parse_resume(data: bytes, filename: str) -> ParsedResume:
    """
    Parse an uploaded resume into structured fields.

    Raises :class:`DocumentParseError` when the document cannot be read.
    """
    try:
        text, backend = extract_text(data, filename)
    except DocumentParseError:
        raise
    except Exception as exc:  # unexpected library failure
        logger.exception("Unexpected extraction error for %s", filename)
        raise DocumentParseError(f"Failed to read {filename}: {exc}") from exc

    sections, sections_found = split_sections(text)
    header_text = sections.get("header", "")
    skills_text = " ".join(
        [sections.get("skills", ""), sections.get("summary", ""), header_text]
    )

    # Skills are detected across the whole document: real resumes bury them in
    # bullet points far more often than in a dedicated skills section.
    all_skills, grouped = extract_skills(text)
    _, header_grouped = extract_skills(skills_text)
    for category, items in header_grouped.items():
        grouped.setdefault(category, [])
        for item in items:
            if item not in grouped[category]:
                grouped[category].append(item)

    experience_entries = _parse_experience_section(sections.get("experience", ""))
    education_entries = _parse_education_section(sections.get("education", ""))

    education_text = sections.get("education", "") or text
    level = taxonomy.education_level(education_text)
    if not level and education_entries:
        level = taxonomy.education_level(
            " ".join(e.degree + " " + e.institution for e in education_entries)
        )

    # Prefer explicit "X years of experience", otherwise use summed durations.
    years = extract_experience_years(text)
    if years == 0 and experience_entries:
        years = round(min(sum(e.duration_years for e in experience_entries), 50.0), 1)

    summary = sections.get("summary", "") or (header_text.split("\n")[0] if header_text else "")

    return ParsedResume(
        filename=filename,
        raw_text=text,
        word_count=len(text.split()),
        name=extract_name(text),
        email=extract_email(text),
        phone=extract_phone(text),
        links=extract_links(text),
        location=extract_location(text),
        summary=summary.strip()[:600],
        skills=all_skills,
        skill_display=[taxonomy.display_name(s) for s in all_skills],
        skills_by_category=grouped,
        experience=experience_entries,
        total_experience_years=years,
        highest_education_level=level,
        education_label=taxonomy.DEGREE_DISPLAY.get(level, "Not specified"),
        education=education_entries,
        certifications=extract_certifications(text),
        sections_found=sections_found,
        parser_backend=backend,
    )