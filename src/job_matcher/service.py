from __future__ import annotations

from src.job_matcher.ai import AIExplainer
from src.job_matcher.config import AppConfig
from src.job_matcher.job_sources import CombinedJobSource, expand_query_tokens
from src.job_matcher.matcher import HeuristicMatcher, build_reason, tokenize
from src.job_matcher.resume_parser import read_resume


class JobMatchService:
    QUERY_WEIGHT_FACTOR = 3
    RESUME_WEIGHT_FACTOR = 0.4

    def __init__(self) -> None:
        self.config = AppConfig()
        self.source = CombinedJobSource()
        self.matcher = HeuristicMatcher()
        self.ai_available = bool(self.config.openai_api_key)
        self.ai_enabled = self.ai_available

    def find_matches(
        self,
        resume_file,
        resume_text: str,
        search_terms: str,
        limit: int | None = None,
        use_ai: bool = False,
    ) -> list[dict]:
        normalized_resume = read_resume(resume_file, resume_text)
        effective_limit = limit or self.config.max_jobs
        candidate_pool_size = min(max(effective_limit * 3, 15), 60)
        jobs = self.source.fetch_jobs(search_terms=search_terms, limit=candidate_pool_size)
        if not jobs:
            return []
        matches = self.matcher.match(normalized_resume, jobs)
        for match in matches:
            match.score = self._calculate_final_score(
                base_score=match.score,
                search_relevance=match.job.search_relevance,
                job_title=match.job.title,
                search_terms=search_terms,
            )
            match.reason = build_reason(match.score, match.matched_keywords, match.missing_keywords)
        matches = sorted(matches, key=lambda item: (item.score, item.job.search_relevance), reverse=True)[:effective_limit]

        if use_ai and self.ai_available:
            try:
                explainer = AIExplainer(
                    api_key=self.config.openai_api_key or "",
                    model=self.config.openai_model,
                )
                matches = explainer.enrich(normalized_resume, matches)
            except Exception:
                pass

        return [
            {
                "job": {
                    "id": item.job.id,
                    "title": item.job.title,
                    "company_name": item.job.company_name,
                    "url": item.job.url,
                    "category": item.job.category,
                    "job_type": item.job.job_type,
                    "publication_date": item.job.publication_date,
                    "candidate_required_location": item.job.candidate_required_location,
                    "salary": item.job.salary,
                    "description_preview": item.job.description_preview,
                    "source": item.job.source,
                    "portal": item.job.portal,
                    "auto_apply_supported": item.job.auto_apply_supported,
                    "search_relevance": item.job.search_relevance,
                },
                "score": item.score,
                "reason": item.reason,
                "matched_keywords": item.matched_keywords,
                "missing_keywords": item.missing_keywords,
            }
            for item in matches
        ]

    def _title_alignment(self, job_title: str, search_terms: str) -> int:
        title_tokens = set(tokenize(job_title))
        query_tokens = set(tokenize(search_terms))
        expanded_tokens = set(expand_query_tokens(search_terms))
        if not query_tokens:
            return 0

        generic_role_tokens = {
            "developer",
            "engineer",
            "software",
            "programmer",
            "analyst",
            "specialist",
            "senior",
            "junior",
            "lead",
        }
        specific_tokens = query_tokens - generic_role_tokens
        overlap = len(title_tokens & query_tokens)
        expanded_overlap = len(title_tokens & expanded_tokens)
        score = min(overlap * 8, 24)
        score += min(max(expanded_overlap - overlap, 0) * 5, 15)
        if specific_tokens and not title_tokens.intersection(specific_tokens | expanded_tokens):
            score -= 12
        return score

    def _title_factor(self, job_title: str, search_terms: str) -> float:
        title_tokens = set(tokenize(job_title))
        query_tokens = set(tokenize(search_terms))
        expanded_tokens = set(expand_query_tokens(search_terms))
        if not query_tokens:
            return 1.0

        generic_role_tokens = {
            "developer",
            "engineer",
            "software",
            "programmer",
            "analyst",
            "specialist",
            "senior",
            "junior",
            "lead",
        }
        specific_tokens = query_tokens - generic_role_tokens
        if not specific_tokens:
            return 1.0
        if title_tokens.intersection(specific_tokens):
            return 1.0
        if title_tokens.intersection(expanded_tokens - query_tokens):
            return 0.85
        return 0.45

    def _calculate_final_score(
        self,
        base_score: int,
        search_relevance: int,
        job_title: str,
        search_terms: str,
    ) -> int:
        query_weight = search_relevance * self.QUERY_WEIGHT_FACTOR
        resume_weight = int(base_score * self.RESUME_WEIGHT_FACTOR)
        title_weight = self._title_alignment(job_title, search_terms)
        raw_score = min(query_weight + resume_weight + title_weight, 100)
        title_factor = self._title_factor(job_title, search_terms)
        return max(0, min(int(raw_score * title_factor), 100))
