from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class JobPosting:
    id: str
    title: str
    company_name: str
    url: str
    category: str
    job_type: str
    publication_date: str
    candidate_required_location: str
    salary: str
    description: str
    description_preview: str
    source: str = "Remotive"
    portal: str = "other"
    auto_apply_supported: bool = False
    search_relevance: int = 0


@dataclass(slots=True)
class MatchResult:
    job: JobPosting
    score: int
    matched_keywords: list[str] = field(default_factory=list)
    missing_keywords: list[str] = field(default_factory=list)
    reason: str = ""
