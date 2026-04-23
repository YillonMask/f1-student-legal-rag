from __future__ import annotations

from dataclasses import dataclass
import re


# IMPORTANT: order matters — more specific topics must come before general ones.
# detect_topic() returns on the first match, so "STEM_OPT" must precede "OPT"
# (otherwise "stem opt" matches the bare "opt" keyword and gets mis-classified).
TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    # Specific sub-topics first — order matters for first-match semantics
    "STEM_OPT": ("stem opt", "stem extension", "i-983", "stem opt extension", "24-month", "24 month extension"),
    "CPT": ("cpt", "curricular practical training", "internship during program"),
    "REDUCED_COURSE_LOAD": ("reduced course load", "rcl", "underload"),
    "PROGRAM_EXTENSION": ("program extension", "extend my i-20", "extend program", "extend my program", "extension request"),
    "SEVIS_TRANSFER": ("transfer sevis", "school transfer", "transfer out", "transfer in"),
    "GRACE_PERIOD": ("grace period", "after graduation", "after completion", "60-day", "60 day grace"),
    "ON_CAMPUS_EMPLOYMENT": ("on-campus employment", "on campus employment", "student employment", "work on campus", "on-campus", "on campus work", "work on-campus"),
    "OFF_CAMPUS_EMPLOYMENT": ("off-campus employment", "off campus employment", "work off campus", "off-campus work"),
    "STATUS_MAINTENANCE": ("maintain status", "status violation", "lawful status"),
    "STATUS_CHANGE": ("change of status", "change status", "change to f-1", "i-539"),
    "VISA_RENEWAL": ("visa renewal", "renew visa", "visa stamp", "consular", "interview waiver"),
    "SEVIS": ("sevis record", "sevp portal", "sevis transfer", "sevis registration"),
    "SSN": ("ssn", "social security number", "social security"),
    "FORMS": ("i-765", "i-907", "form ds-2019"),
    "I20": ("i-20", "i20", "new i-20", "travel i-20"),
    # Broad topics last — matched only when nothing more specific fires
    "OPT": ("optional practical training", "ead card", "post-completion opt", "opt application", "apply for opt", "opt "),
    "TRAVEL": ("travel", "reenter", "re-entry", "travel signature", "return to the us"),
    "FULL_TIME_ENROLLMENT": ("full-time enrollment", "full time enrollment", "course load", "credit hours", "full-time", "full time"),
}


@dataclass(frozen=True)
class QueryProfile:
    filters: dict[str, str | bool]
    assumptions: list[str]
    topic: str | None = None
    all_topics: tuple[str, ...] = ()
    explicit_visa_type: bool = False


def infer_query_profile(query: str) -> QueryProfile:
    lowered = query.lower()
    filters: dict[str, str | bool] = {}
    assumptions: list[str] = []
    explicit_visa_type = False

    visa_type = detect_visa_type(lowered)
    if visa_type:
        filters["visa_type"] = visa_type
        explicit_visa_type = True
    else:
        filters["visa_type"] = "F-1"
        assumptions.append(
            "This answer assumes you are asking as an F-1 student at Northeastern University."
        )

    topic = detect_topic(lowered)
    all_topics = detect_all_topics(lowered)
    if topic:
        filters["topic"] = topic

    if any(token in lowered for token in ("ogs", "northeastern", "advisor", "office of global services")):
        # Use source_name string filter instead of school_specific boolean — ChromaDB 1.x has
        # a bug where bool values inside multi-clause $and expressions return empty results.
        filters["source_name"] = "Northeastern OGS"

    return QueryProfile(
        filters=filters,
        assumptions=assumptions,
        topic=topic,
        all_topics=tuple(all_topics),
        explicit_visa_type=explicit_visa_type,
    )


def detect_visa_type(lowered_query: str) -> str | None:
    patterns = {
        "F-1": (r"\bf-?1\b", r"\bsevis\b", r"\bi-20\b"),
        "J-1": (r"\bj-?1\b", r"\bds-2019\b", r"\bacademic training\b"),
    }
    for visa_type, regexes in patterns.items():
        if any(re.search(regex, lowered_query) for regex in regexes):
            return visa_type
    return None


def detect_topic(lowered_query: str) -> str | None:
    """Return the first (most-specific) matching topic."""
    for topic, keywords in TOPIC_KEYWORDS.items():
        if any(keyword in lowered_query for keyword in keywords):
            return topic
    return None


def detect_all_topics(lowered_query: str) -> list[str]:
    """Return every matching topic — used for multi-topic $or filter."""
    found: list[str] = []
    for topic, keywords in TOPIC_KEYWORDS.items():
        if any(keyword in lowered_query for keyword in keywords):
            found.append(topic)
    return found
