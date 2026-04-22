from __future__ import annotations

import html
import os
import re
from dataclasses import dataclass
from typing import Any

import requests

from src.job_matcher.models import JobPosting


REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"
ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"
REMOTEOK_API_URL = "https://remoteok.com/api"
GUPY_API_URL = "https://api.gupy.io/api/v1/jobs"
DEFAULT_HEADERS = {
    "User-Agent": "MatchCV-AI/1.0 (+https://local.app)",
    "Accept": "application/json",
}
QUERY_SYNONYMS = {
    "devops": ["sre", "platform", "cloud", "aws", "azure", "gcp", "docker", "kubernetes", "terraform", "ci", "cd", "cicd", "infrastructure", "automation"],
    "developer": ["engineer", "programmer", "software"],
    "software": ["developer", "engineer", "backend", "frontend", "fullstack"],
    "python": ["django", "flask", "fastapi", "pandas"],
    "delphi": ["pascal", "object pascal", "firebird", "desktop"],
    "dados": ["data", "analytics", "bi", "sql", "powerbi", "tableau"],
    "suporte": ["support", "helpdesk", "customer support", "technical support"],
}


@dataclass(frozen=True, slots=True)
class SearchContext:
    terms: str
    phrase: str
    has_terms: bool
    query_tokens: set[str]
    expanded_tokens: set[str]


def detect_portal(url: str) -> tuple[str, bool]:
    lowered = (url or "").lower()
    if "boards.greenhouse.io" in lowered or "job-boards.greenhouse.io" in lowered:
        return "greenhouse", True
    if "jobs.lever.co" in lowered or "hire.lever.co" in lowered:
        return "lever", True
    return "other", False


def strip_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", text or "")
    clean = html.unescape(clean)
    clean = re.sub(r"\s+", " ", clean)
    return clean.strip()


def tokenize_query(text: str) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9+#.]+", (text or "").lower()) if len(token) > 1]


def expand_query_tokens(search_terms: str) -> list[str]:
    tokens = tokenize_query(search_terms)
    expanded = list(tokens)
    for token in tokens:
        expanded.extend(QUERY_SYNONYMS.get(token, []))
    return list(dict.fromkeys(expanded))


def build_search_context(search_terms: str) -> SearchContext:
    normalized_terms = (search_terms or "").strip()
    query_tokens = set(tokenize_query(normalized_terms))
    expanded_tokens = set(expand_query_tokens(normalized_terms))
    return SearchContext(
        terms=normalized_terms,
        phrase=normalized_terms.lower(),
        has_terms=bool(normalized_terms),
        query_tokens=query_tokens,
        expanded_tokens=expanded_tokens,
    )


def normalize_publication_date(value: Any) -> str:
    return str(value or "")


def _extract_items(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []

    for key in ("results", "data", "items", "jobs", "vagas", "content"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    return []


def _first_text(payload: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        if value is not None and not isinstance(value, (dict, list)):
            return str(value)
    return ""


def compute_search_relevance(job: JobPosting, context: SearchContext) -> int:
    if not context.has_terms:
        return 1

    query_tokens = context.query_tokens
    expanded_tokens = context.expanded_tokens
    if not query_tokens:
        return 1

    title_text = job.title.lower()
    haystack = " ".join(
        [
            job.title,
            job.category,
            job.company_name,
            job.candidate_required_location,
            job.description_preview,
            strip_html(job.description),
            job.job_type,
        ]
    ).lower()
    title_tokens = set(tokenize_query(job.title))
    haystack_tokens = set(tokenize_query(haystack))
    phrase = context.phrase

    score = 0
    if phrase in title_text:
        score += 12
    if phrase in haystack:
        score += 8

    original_token_score = 0
    for token in query_tokens:
        if token in title_tokens:
            original_token_score += 6
        elif token in haystack_tokens:
            original_token_score += 3
    score += original_token_score

    should_score_expanded_terms = original_token_score > 0 or len(query_tokens) == 1

    if should_score_expanded_terms:
        for token in expanded_tokens:
            if token in query_tokens:
                continue
            if token in title_tokens:
                score += 4
            elif token in haystack_tokens:
                score += 2

    return score


def _dedupe_jobs(jobs: list[JobPosting]) -> list[JobPosting]:
    deduped: dict[str, JobPosting] = {}
    for job in jobs:
        key = (job.url or "").strip().lower()
        if not key:
            key = f"{job.title.strip().lower()}::{job.company_name.strip().lower()}"

        existing = deduped.get(key)
        if existing is None or job.search_relevance > existing.search_relevance:
            deduped[key] = job
    return list(deduped.values())


def _rank_and_filter_jobs(jobs: list[JobPosting], context: SearchContext, limit: int) -> list[JobPosting]:
    jobs = _dedupe_jobs(jobs)
    if context.has_terms:
        jobs = [job for job in jobs if job.search_relevance > 0]
    jobs.sort(key=lambda job: (job.search_relevance, job.publication_date), reverse=True)
    return jobs[:limit]


def _build_remoteok_salary(salary_min: int, salary_max: int) -> str:
    if not salary_min and not salary_max:
        return ""
    return f"USD {salary_min:,} - {salary_max:,}".replace(",", ".")


class RemotiveJobSource:
    source_name = "Remotive"

    def fetch_jobs(self, search_terms: str, limit: int) -> list[JobPosting]:
        context = build_search_context(search_terms)
        response = requests.get(
            REMOTIVE_API_URL,
            params={"search": context.terms} if context.has_terms else {},
            headers=DEFAULT_HEADERS,
            timeout=30,
        )
        response.raise_for_status()
        payload: dict[str, Any] = response.json()

        jobs: list[JobPosting] = []
        for item in payload.get("jobs", []):
            description_preview = strip_html(item.get("description", ""))[:500]
            portal, auto_apply_supported = detect_portal(item.get("url", ""))
            job = JobPosting(
                id=str(item.get("id", "")),
                title=item.get("title", ""),
                company_name=item.get("company_name", ""),
                url=item.get("url", ""),
                category=item.get("category", ""),
                job_type=item.get("job_type", ""),
                publication_date=normalize_publication_date(item.get("publication_date", "")),
                candidate_required_location=item.get("candidate_required_location", ""),
                salary=item.get("salary", ""),
                description=item.get("description", ""),
                description_preview=description_preview,
                source=self.source_name,
                portal=portal,
                auto_apply_supported=auto_apply_supported,
            )
            job.search_relevance = compute_search_relevance(job, context)
            jobs.append(job)

        return _rank_and_filter_jobs(jobs, context, limit)


class ArbeitnowJobSource:
    source_name = "Arbeitnow"

    def fetch_jobs(self, search_terms: str, limit: int) -> list[JobPosting]:
        context = build_search_context(search_terms)
        jobs: list[JobPosting] = []
        for page in range(1, 4):
            try:
                response = requests.get(
                    ARBEITNOW_API_URL,
                    params={"page": page, "search": context.terms} if context.has_terms else {"page": page},
                    headers=DEFAULT_HEADERS,
                    timeout=30,
                )
                response.raise_for_status()
                payload: dict[str, Any] = response.json()
            except Exception:
                if jobs:
                    break
                raise

            for item in payload.get("data", []):
                description = item.get("description", "")
                description_preview = strip_html(description)[:500]
                url = item.get("url", "")
                portal, auto_apply_supported = detect_portal(url)
                job_types = item.get("job_types", []) or []
                tags = item.get("tags", []) or []
                category = ", ".join(tags[:4]) if tags else "General"
                location = item.get("location", "")
                if item.get("remote"):
                    location = f"{location} | Remote".strip(" |")

                job = JobPosting(
                    id=item.get("slug", "") or url,
                    title=item.get("title", ""),
                    company_name=item.get("company_name", ""),
                    url=url,
                    category=category,
                    job_type=", ".join(job_types),
                    publication_date=normalize_publication_date(item.get("created_at", "")),
                    candidate_required_location=location,
                    salary="",
                    description=description,
                    description_preview=description_preview,
                    source=self.source_name,
                    portal=portal,
                    auto_apply_supported=auto_apply_supported,
                )
                job.search_relevance = compute_search_relevance(job, context)
                jobs.append(job)

        return _rank_and_filter_jobs(jobs, context, limit)


class RemoteOkJobSource:
    source_name = "RemoteOK"

    def fetch_jobs(self, search_terms: str, limit: int) -> list[JobPosting]:
        context = build_search_context(search_terms)
        response = requests.get(
            REMOTEOK_API_URL,
            params={"tags": context.terms} if context.has_terms else {},
            headers=DEFAULT_HEADERS,
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()

        jobs: list[JobPosting] = []
        for item in payload:
            if not isinstance(item, dict) or "position" not in item:
                continue

            tags = item.get("tags", []) or []
            salary_min = int(item.get("salary_min") or 0)
            salary_max = int(item.get("salary_max") or 0)
            salary = _build_remoteok_salary(salary_min, salary_max)

            url = item.get("url", "")
            portal, auto_apply_supported = detect_portal(item.get("apply_url", "") or url)
            job = JobPosting(
                id=str(item.get("id", "")),
                title=item.get("position", ""),
                company_name=item.get("company", ""),
                url=url,
                category=", ".join(tags[:6]),
                job_type="Remote",
                publication_date=normalize_publication_date(item.get("date", "")),
                candidate_required_location=item.get("location", "") or "Remote",
                salary=salary,
                description=item.get("description", ""),
                description_preview=strip_html(item.get("description", ""))[:500],
                source=self.source_name,
                portal=portal,
                auto_apply_supported=auto_apply_supported,
            )
            job.search_relevance = compute_search_relevance(job, context)
            jobs.append(job)

        return _rank_and_filter_jobs(jobs, context, limit)


class GupyJobSource:
    source_name = "Gupy"

    def __init__(self, api_token: str | None = None) -> None:
        self.api_token = api_token if api_token is not None else os.getenv("GUPY_API_TOKEN", "")

    def fetch_jobs(self, search_terms: str, limit: int) -> list[JobPosting]:
        if not self.api_token:
            return []

        context = build_search_context(search_terms)
        headers = {**DEFAULT_HEADERS, "Authorization": f"Bearer {self.api_token}"}
        jobs: list[JobPosting] = []
        per_page = min(max(limit, 20), 100)

        for page in range(1, 4):
            response = requests.get(
                GUPY_API_URL,
                params={
                    "status": "published",
                    "publicationType": "external",
                    "fields": "all",
                    "perPage": per_page,
                    "page": page,
                    "search": context.terms,
                },
                headers=headers,
                timeout=30,
            )
            response.raise_for_status()
            payload: Any = response.json()

            for item in _extract_items(payload):
                job_id = _first_text(item, ("id", "jobId"))
                title = _first_text(item, ("name", "roleName", "title"))
                company_name = _first_text(item, ("careerPageName", "subsidiaryName", "branchName", "companyName")) or "Gupy"
                description = " ".join(
                    part
                    for part in (
                        _first_text(item, ("description",)),
                        _first_text(item, ("responsibilities",)),
                        _first_text(item, ("prerequisites",)),
                        _first_text(item, ("additionalInformation",)),
                    )
                    if part
                )
                city = _first_text(item, ("addressCity",))
                state = _first_text(item, ("addressStateShortName", "addressState"))
                workplace = _first_text(item, ("workplaceType",))
                location = " / ".join(part for part in (city, state, workplace) if part)
                url = _first_text(item, ("jobUrl", "url", "applicationUrl"))
                if not url and job_id:
                    url = f"https://portal.gupy.io/job-search/description/{job_id}"

                portal, auto_apply_supported = detect_portal(url)
                job = JobPosting(
                    id=job_id,
                    title=title,
                    company_name=company_name,
                    url=url,
                    category=_first_text(item, ("departmentName", "roleName", "type")),
                    job_type=_first_text(item, ("type", "publicationType")),
                    publication_date=normalize_publication_date(_first_text(item, ("publishedAt", "createdAt", "updatedAt"))),
                    candidate_required_location=location,
                    salary=_first_text(item, ("salary",)),
                    description=description,
                    description_preview=strip_html(description)[:500],
                    source=self.source_name,
                    portal=portal,
                    auto_apply_supported=auto_apply_supported,
                )
                job.search_relevance = compute_search_relevance(job, context)
                jobs.append(job)

        return _rank_and_filter_jobs(jobs, context, limit)


class CathoJobSource:
    source_name = "Catho"

    def __init__(self, api_token: str | None = None, api_url: str | None = None) -> None:
        self.api_token = api_token if api_token is not None else os.getenv("CATHO_API_TOKEN", "")
        self.api_url = api_url if api_url is not None else os.getenv("CATHO_API_URL", "")

    def fetch_jobs(self, search_terms: str, limit: int) -> list[JobPosting]:
        if not self.api_token or not self.api_url:
            return []

        context = build_search_context(search_terms)
        headers = {**DEFAULT_HEADERS, "Authorization": f"Bearer {self.api_token}"}
        response = requests.get(
            self.api_url,
            params={"q": context.terms, "limit": limit},
            headers=headers,
            timeout=30,
        )
        response.raise_for_status()

        jobs: list[JobPosting] = []
        for item in _extract_items(response.json()):
            title = _first_text(item, ("title", "titulo", "name", "cargo"))
            company_name = _first_text(item, ("company", "empresa", "company_name", "nomeEmpresa")) or "Catho"
            description = _first_text(item, ("description", "descricao", "activities", "requisitos"))
            city = _first_text(item, ("city", "cidade"))
            state = _first_text(item, ("state", "uf", "estado"))
            location = " / ".join(part for part in (city, state) if part)
            url = _first_text(item, ("url", "link", "jobUrl", "applicationUrl"))
            portal, auto_apply_supported = detect_portal(url)

            job = JobPosting(
                id=_first_text(item, ("id", "jobId", "codigo")),
                title=title,
                company_name=company_name,
                url=url,
                category=_first_text(item, ("category", "categoria", "area")),
                job_type=_first_text(item, ("job_type", "tipo", "contractType")),
                publication_date=normalize_publication_date(_first_text(item, ("date", "createdAt", "publishedAt", "dataPublicacao"))),
                candidate_required_location=location,
                salary=_first_text(item, ("salary", "salario", "salaryRange")),
                description=description,
                description_preview=strip_html(description)[:500],
                source=self.source_name,
                portal=portal,
                auto_apply_supported=auto_apply_supported,
            )
            job.search_relevance = compute_search_relevance(job, context)
            jobs.append(job)

        return _rank_and_filter_jobs(jobs, context, limit)


class CombinedJobSource:
    def __init__(self) -> None:
        self.sources = [
            RemotiveJobSource(),
            ArbeitnowJobSource(),
            RemoteOkJobSource(),
            GupyJobSource(),
            CathoJobSource(),
        ]

    def fetch_jobs(self, search_terms: str, limit: int) -> list[JobPosting]:
        context = build_search_context(search_terms)
        combined: list[JobPosting] = []
        per_source_limit = max(limit, 40)

        for source in self.sources:
            try:
                combined.extend(source.fetch_jobs(search_terms=search_terms, limit=per_source_limit))
            except Exception:
                continue

        deduped = _rank_and_filter_jobs(combined, context, len(combined))
        ranked_jobs = deduped
        ranked_jobs.sort(
            key=lambda job: (
                job.search_relevance,
                1 if job.auto_apply_supported else 0,
                job.publication_date,
            ),
            reverse=True,
        )
        return ranked_jobs[:limit]
