from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re

from pypdf import PdfReader

from rag.config import settings


SUPPORTED_SUFFIXES = {".md", ".pdf", ".txt"}


HEADING_PATTERN = re.compile(r"^(#{1,6}\s+.+|[A-Z][A-Z0-9\s:()/,&-]{5,})$")


@dataclass(frozen=True)
class DocumentSection:
    text: str
    page_number: int | None = None
    heading: str | None = None


@dataclass(frozen=True)
class Document:
    path: Path
    sections: list[DocumentSection]
    metadata: dict[str, str | int | bool]


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    source: str
    chunk_index: int
    text: str
    page_start: int | None = None
    page_end: int | None = None
    section_heading: str | None = None
    metadata: dict[str, str | int | bool] | None = None


def load_documents(documents_dir: Path | None = None) -> list[Document]:
    root = documents_dir or settings.documents_dir
    root.mkdir(parents=True, exist_ok=True)

    documents: list[Document] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue

        sections, inline_metadata = read_document(path)
        if sections:
            metadata = build_document_metadata(path, root, inline_metadata)
            documents.append(Document(path=path, sections=sections, metadata=metadata))

    return documents


def read_document(path: Path) -> tuple[list[DocumentSection], dict[str, str]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        reader = PdfReader(str(path))
        sections: list[DocumentSection] = []
        for index, page in enumerate(reader.pages, start=1):
            normalized = normalize_text(page.extract_text() or "")
            if normalized:
                sections.append(DocumentSection(text=normalized, page_number=index))
        return sections, {}

    text = path.read_text(encoding="utf-8", errors="ignore")
    body, metadata = parse_frontmatter(text)
    return split_plaintext_sections(body), metadata


def normalize_text(text: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def split_plaintext_sections(text: str) -> list[DocumentSection]:
    sections: list[DocumentSection] = []
    current_heading: str | None = None

    for raw_block in re.split(r"\n\s*\n+", text):
        normalized = normalize_text(raw_block)
        if not normalized:
            continue

        lines = normalized.splitlines()
        if len(lines) > 1 and is_heading_block(lines[0]):
            current_heading = normalize_heading(lines[0])
            body = normalize_text("\n".join(lines[1:]))
            if body:
                sections.append(DocumentSection(text=body, heading=current_heading))
            continue

        if is_heading_block(normalized):
            current_heading = normalize_heading(normalized)
            continue

        sections.append(DocumentSection(text=normalized, heading=current_heading))

    return sections


def is_heading_block(text: str) -> bool:
    stripped = text.strip()
    if "\n" in stripped or not stripped:
        return False
    if HEADING_PATTERN.match(stripped):
        return True
    if len(stripped) > 80 or stripped.endswith((".", "?", "!", ":")):
        return False
    words = stripped.split()
    if not words or len(words) > 12:
        return False
    alpha_words = [word for word in words if any(char.isalpha() for char in word)]
    if not alpha_words:
        return False
    capitalized = sum(1 for word in alpha_words if word[0].isupper())
    return capitalized >= max(1, len(alpha_words) - 1)


def normalize_heading(text: str) -> str:
    return text.lstrip("#").strip()


def parse_frontmatter(text: str) -> tuple[str, dict[str, str]]:
    stripped = text.lstrip()
    if not stripped.startswith("---"):
        return text, {}

    lines = stripped.splitlines()
    if not lines or lines[0].strip() != "---":
        return text, {}

    end_index = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end_index = index
            break

    if end_index is None:
        return text, {}

    metadata: dict[str, str] = {}
    for line in lines[1:end_index]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip().strip("\"'")

    body = "\n".join(lines[end_index + 1 :]).lstrip()
    return body, metadata


def build_document_metadata(
    path: Path,
    root: Path,
    inline_metadata: dict[str, str],
) -> dict[str, str | int | bool]:
    relative_path = path.resolve().relative_to(root.resolve())
    path_parts = [part.lower() for part in relative_path.parts[:-1]]
    metadata_tokens = collect_metadata_tokens(relative_path)

    metadata: dict[str, str | int | bool] = {
        "doc_title": humanize_title(path.stem),
        "source_name": infer_source_name(path_parts),
        "source_type": infer_source_type(path_parts),
        "authority_level": infer_authority_level(path_parts),
        "school_specific": infer_school_specific(path_parts),
        "school_name": "Northeastern University" if "northeastern_ogs" in path_parts else "",
        "visa_type": infer_visa_type(path_parts),
        "topic": infer_topic(metadata_tokens),
        "subtopic": infer_subtopic(path_parts, metadata_tokens),
        "audience": infer_audience(metadata_tokens),
        "campus_process_related": infer_school_specific(path_parts),
        "is_primary_guidance": infer_primary_guidance(path_parts),
        "effective_date": "",
        "last_updated": "",
        "url": "",
    }

    for key, value in inline_metadata.items():
        normalized_key = key.strip().lower()
        if normalized_key in {"school_specific", "campus_process_related", "is_primary_guidance"}:
            metadata[normalized_key] = parse_bool(value)
            continue
        if normalized_key == "extra_topics":
            metadata[normalized_key] = normalize_csv(value)
            continue
        metadata[normalized_key] = value

    metadata["source_path"] = relative_path.as_posix()
    return metadata


def humanize_title(stem: str) -> str:
    return re.sub(r"[_-]+", " ", stem).strip().title()


def infer_source_name(path_parts: list[str]) -> str:
    mapping = {
        "northeastern_ogs": "Northeastern OGS",
        "uscis": "USCIS",
        "studyinthestates": "Study in the States",
        "sevp_ice": "SEVP/ICE",
        "state_gov": "travel.state.gov",
        "regulations": "Federal Regulations",
    }
    for part in path_parts:
        if part in mapping:
            return mapping[part]
    return "Local Document"


def infer_source_type(path_parts: list[str]) -> str:
    if "northeastern_ogs" in path_parts:
        return "school_guidance"
    if "uscis" in path_parts:
        return "federal_agency"
    if "studyinthestates" in path_parts or "sevp_ice" in path_parts or "state_gov" in path_parts:
        return "official_guidance"
    if "regulations" in path_parts:
        return "regulation"
    return "reference"


def infer_authority_level(path_parts: list[str]) -> str:
    if "regulations" in path_parts:
        return "regulatory_text"
    if any(part in path_parts for part in {"uscis", "studyinthestates", "sevp_ice", "state_gov"}):
        return "official_federal"
    if "northeastern_ogs" in path_parts:
        return "school"
    return "reference"


def infer_school_specific(path_parts: list[str]) -> bool:
    return "northeastern_ogs" in path_parts


def infer_primary_guidance(path_parts: list[str]) -> bool:
    return any(
        part in path_parts
        for part in {"uscis", "studyinthestates", "sevp_ice", "state_gov", "regulations"}
    )


def infer_visa_type(path_parts: list[str]) -> str:
    for visa_type in ("f1", "j1", "h1b"):
        if visa_type in path_parts:
            return visa_type.upper().replace("1", "-1")
    return "F-1"


def infer_topic(metadata_tokens: list[str]) -> str:
    # Specific (often bigram) tokens are checked first via PRIORITY_TOPIC_MAP so they
    # can override a more-general match that appears later in the token list.
    # e.g. "stem_opt" (bigram from "f1_stem_opt_extension") beats bare "extension" → PROGRAM_EXTENSION.
    PRIORITY_TOPIC_MAP: dict[str, str] = {
        "stem_opt": "STEM_OPT",
        "stem_opt_extension": "STEM_OPT",
        "stem_opt_hub": "STEM_OPT",
        "curricular_practical": "CPT",
        "practical_training_cpt": "CPT",
        "on_campus_employment": "ON_CAMPUS_EMPLOYMENT",
        "off_campus_employment": "OFF_CAMPUS_EMPLOYMENT",
        "reduced_course_load": "REDUCED_COURSE_LOAD",
        "program_extension": "PROGRAM_EXTENSION",
        "status_maintenance": "STATUS_MAINTENANCE",
        "status_change": "STATUS_CHANGE",
        "full_time_enrollment": "FULL_TIME_ENROLLMENT",
        "grace_period": "GRACE_PERIOD",
        "visa_renewal": "VISA_RENEWAL",
        "sevis_help_hub": "SEVIS_HELP_HUB",
        "sevp_portal": "SEVP_PORTAL",
        "forms_filing": "FORMS",
        "change_status": "STATUS_CHANGE",
        "policy_manual": "POLICY_MANUAL",
        "policy_updates": "POLICY_UPDATES",
        "school_officials": "SCHOOL_OFFICIALS",
    }
    FALLBACK_TOPIC_MAP: dict[str, str] = {
        "i20": "I20",
        "cpt": "CPT",
        "ssn": "SSN",
        "opt": "OPT",
        "travel": "TRAVEL",
        "transfer": "SEVIS_TRANSFER",
        "employment": "EMPLOYMENT",
        "forms": "FORMS",
        "sevis": "SEVIS",
        "enrollment": "FULL_TIME_ENROLLMENT",
        "extension": "PROGRAM_EXTENSION",
        "visa": "VISA_RENEWAL",
    }
    # Priority pass: any specific bigram/compound token wins
    for token in reversed(metadata_tokens):
        if token in PRIORITY_TOPIC_MAP:
            return PRIORITY_TOPIC_MAP[token]
    # Fallback pass: generic unigrams
    for token in reversed(metadata_tokens):
        if token in FALLBACK_TOPIC_MAP:
            return FALLBACK_TOPIC_MAP[token]
    return "GENERAL"


def infer_subtopic(path_parts: list[str], metadata_tokens: list[str]) -> str:
    ignored = {
        "northeastern_ogs",
        "uscis",
        "studyinthestates",
        "sevp_ice",
        "state_gov",
        "regulations",
        "f1",
        "j1",
        "h1b",
    }
    for part in reversed(path_parts):
        if part not in ignored:
            return part.replace("-", "_").upper()
    for token in reversed(metadata_tokens):
        if token not in ignored:
            return token.upper()
    return "GENERAL"


def infer_audience(metadata_tokens: list[str]) -> str:
    if "new_students" in metadata_tokens:
        return "new_student"
    if "graduation" in metadata_tokens or "grace_period" in metadata_tokens:
        return "graduating_student"
    if "opt" in metadata_tokens or "stem_opt" in metadata_tokens:
        return "alumni_on_opt"
    return "current_student"


def collect_metadata_tokens(relative_path: Path) -> list[str]:
    tokens: list[str] = []
    for raw_part in relative_path.parts:
        stem = Path(raw_part).stem
        for piece in {raw_part, stem}:
            normalized = normalize_metadata_token(piece)
            if not normalized:
                continue
            tokens.append(normalized)
            unigrams = split_metadata_token(normalized)
            tokens.extend(unigrams)
            # Also add adjacent bigrams so that compound terms like "stem_opt" are
            # recognisable even when the filename stores them as "stem_opt_extension".
            tokens.extend(make_bigrams(unigrams))
    return tokens


def normalize_metadata_token(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return normalized


def split_metadata_token(value: str) -> list[str]:
    return [piece for piece in value.split("_") if piece]


def make_bigrams(tokens: list[str]) -> list[str]:
    """Return adjacent pairs joined with underscore, e.g. ['stem','opt'] → ['stem_opt']."""
    return [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]


def parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y"}


def normalize_csv(value: str) -> str:
    items = [item.strip() for item in value.split(",") if item.strip()]
    return json.dumps(items)


def chunk_documents(documents: list[Document]) -> list[Chunk]:
    chunks: list[Chunk] = []
    root = settings.documents_dir.resolve()

    for document in documents:
        relative_path = document.path.resolve().relative_to(root)
        for chunk_index, chunk in enumerate(split_sections(document.sections), start=1):
            chunk_id = f"{relative_path.as_posix()}::{chunk_index}"
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    source=relative_path.as_posix(),
                    chunk_index=chunk_index,
                    text=chunk["text"],
                    page_start=chunk["page_start"],
                    page_end=chunk["page_end"],
                    section_heading=chunk["section_heading"],
                    metadata=document.metadata,
                )
            )

    return chunks


def split_sections(sections: list[DocumentSection]) -> list[dict[str, str | int | None]]:
    chunk_size = settings.chunk_size
    chunk_overlap = settings.chunk_overlap
    if chunk_overlap >= chunk_size:
        raise ValueError("Chunk overlap must be smaller than chunk size.")

    chunks: list[dict[str, str | int | None]] = []
    current_sections: list[DocumentSection] = []
    current_length = 0

    for section in sections:
        if len(section.text) > chunk_size:
            for piece in split_large_section(section.text, chunk_size, chunk_overlap):
                oversized_section = DocumentSection(
                    text=piece,
                    page_number=section.page_number,
                    heading=section.heading,
                )
                current_sections, current_length = append_chunk_section(
                    oversized_section,
                    current_sections,
                    current_length,
                    chunks,
                    chunk_size,
                    chunk_overlap,
                )
            continue

        current_sections, current_length = append_chunk_section(
            section,
            current_sections,
            current_length,
            chunks,
            chunk_size,
            chunk_overlap,
        )

    if current_sections:
        chunks.append(build_chunk(current_sections))

    return chunks


def append_chunk_section(
    section: DocumentSection,
    current_sections: list[DocumentSection],
    current_length: int,
    chunks: list[dict[str, str | int | None]],
    chunk_size: int,
    chunk_overlap: int,
) -> tuple[list[DocumentSection], int]:
    separator_length = 2 if current_sections else 0
    if current_sections and current_length + separator_length + len(section.text) > chunk_size:
        chunks.append(build_chunk(current_sections))
        current_sections = overlap_sections(current_sections, chunk_overlap)
        current_length = joined_length(current_sections)

    if current_sections and current_length + 2 + len(section.text) > chunk_size:
        chunks.append(build_chunk(current_sections))
        current_sections = []
        current_length = 0

    current_sections.append(section)
    current_length = joined_length(current_sections)
    return current_sections, current_length


def overlap_sections(
    sections: list[DocumentSection], chunk_overlap: int
) -> list[DocumentSection]:
    overlap: list[DocumentSection] = []
    total = 0

    for section in reversed(sections):
        extra = len(section.text) + (2 if overlap else 0)
        if overlap and total >= chunk_overlap:
            break
        overlap.append(section)
        total += extra

    overlap.reverse()
    return overlap


def joined_length(sections: list[DocumentSection]) -> int:
    if not sections:
        return 0
    return len("\n\n".join(section.text for section in sections))


def build_chunk(sections: list[DocumentSection]) -> dict[str, str | int | None]:
    page_numbers = [section.page_number for section in sections if section.page_number]
    section_heading = next((section.heading for section in sections if section.heading), None)
    return {
        "text": "\n\n".join(section.text for section in sections).strip(),
        "page_start": min(page_numbers) if page_numbers else None,
        "page_end": max(page_numbers) if page_numbers else None,
        "section_heading": section_heading,
    }


def split_large_section(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    words = text.split()
    if not words:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(words):
        current_words: list[str] = []
        current_length = 0
        end = start

        while end < len(words):
            word = words[end]
            candidate_length = current_length + len(word) + (1 if current_words else 0)
            if current_words and candidate_length > chunk_size:
                break
            current_words.append(word)
            current_length = candidate_length
            end += 1

        if not current_words:
            current_words.append(words[end])
            end += 1

        chunks.append(" ".join(current_words))
        if end >= len(words):
            break

        overlap_words: list[str] = []
        overlap_length = 0
        for word in reversed(current_words):
            extra = len(word) + (1 if overlap_words else 0)
            if overlap_words and overlap_length >= chunk_overlap:
                break
            overlap_words.append(word)
            overlap_length += extra
        overlap_count = len(overlap_words)
        start = max(start + 1, end - overlap_count)

    return chunks
