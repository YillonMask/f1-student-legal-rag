from __future__ import annotations

from dataclasses import dataclass
import re


TOPIC_KEYWORDS: dict[str, tuple[str, ...]] = {
    "CPT": ("cpt", "curricular practical training", "internship during program"),
    "OPT": ("opt", "optional practical training", "ead", "post-completion opt"),
    "STEM_OPT": ("stem opt", "stem extension", "i-983"),
    "TRAVEL": ("travel", "reenter", "re-entry", "travel signature", "return to the us"),
    "VISA_RENEWAL": ("visa renewal", "renew visa", "visa stamp", "consular", "interview waiver"),
    "I20": ("i-20", "i20", "new i-20", "travel i-20"),
    "FULL_TIME_ENROLLMENT": ("full-time", "full time", "credits", "course load"),
    "REDUCED_COURSE_LOAD": ("reduced course load", "rcl", "underload"),
    "PROGRAM_EXTENSION": ("program extension", "extend my i-20", "extend program"),
    "SEVIS_TRANSFER": ("transfer sevis", "school transfer", "transfer out", "transfer in"),
    "GRACE_PERIOD": ("grace period", "after graduation", "after completion"),
    "ON_CAMPUS_EMPLOYMENT": ("on-campus", "on campus", "student employment"),
    "OFF_CAMPUS_EMPLOYMENT": ("off-campus", "off campus", "work off campus"),
    "STATUS_MAINTENANCE": ("maintain status", "status violation", "lawful status"),
    "STATUS_CHANGE": ("change of status", "change status", "change to f-1", "i-539"),
    "SSN": ("ssn", "social security number", "social security"),
    "FORMS": ("i-765", "i-539", "i-907", "form i-20", "form ds-2019"),
    "SEVIS": ("sevis", "sevp portal", "sevis record"),
}


@dataclass(frozen=True)
class QueryProfile:
    filters: dict[str, str | bool]
    assumptions: list[str]
    topic: str | None = None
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
    if topic:
        filters["topic"] = topic

    if any(token in lowered for token in ("ogs", "northeastern", "advisor", "office of global services")):
        filters["school_specific"] = True

    return QueryProfile(
        filters=filters,
        assumptions=assumptions,
        topic=topic,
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
    for topic, keywords in TOPIC_KEYWORDS.items():
        if any(keyword in lowered_query for keyword in keywords):
            return topic
    return None
