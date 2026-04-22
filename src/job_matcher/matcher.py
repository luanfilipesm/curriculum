from __future__ import annotations

import re
from collections import Counter

from src.job_matcher.models import JobPosting, MatchResult


STOPWORDS = {
    "and",
    "the",
    "for",
    "com",
    "para",
    "with",
    "that",
    "you",
    "your",
    "have",
    "are",
    "uma",
    "como",
    "em",
    "de",
    "da",
    "do",
    "dos",
    "das",
    "por",
    "com",
    "na",
    "no",
    "to",
    "in",
    "of",
    "on",
}

PRIORITY_SKILLS = {
    "python",
    "sql",
    "excel",
    "power bi",
    "tableau",
    "aws",
    "azure",
    "gcp",
    "docker",
    "kubernetes",
    "javascript",
    "typescript",
    "react",
    "node",
    "java",
    "c#",
    "php",
    "golang",
    "machine learning",
    "ai",
    "llm",
    "nlp",
    "fastapi",
    "django",
    "flask",
    "streamlit",
    "git",
    "linux",
    "agile",
    "scrum",
}


def tokenize(text: str) -> list[str]:
    normalized = text.lower()
    normalized = re.sub(r"[^a-z0-9+#.\s-]", " ", normalized)
    tokens = [token.strip("-") for token in normalized.split()]
    return [token for token in tokens if len(token) > 1 and token not in STOPWORDS]


def extract_keywords(text: str, limit: int = 25) -> list[str]:
    tokens = tokenize(text)
    counts = Counter(tokens)

    boosted = []
    lowered_text = text.lower()
    for skill in PRIORITY_SKILLS:
        if skill in lowered_text:
            boosted.append(skill)

    top_tokens = [word for word, _ in counts.most_common(limit)]
    ordered = []
    for item in boosted + top_tokens:
        if item not in ordered:
            ordered.append(item)
    return ordered[:limit]


def build_reason(score: int, matched_keywords: list[str], missing_keywords: list[str]) -> str:
    if score >= 80:
        prefix = "Alto encaixe"
    elif score >= 60:
        prefix = "Bom potencial de encaixe"
    elif score >= 40:
        prefix = "Encaixe moderado"
    else:
        prefix = "Baixo encaixe"

    matched_text = ", ".join(matched_keywords[:6]) or "poucos termos em comum"
    missing_text = ", ".join(missing_keywords[:4]) or "sem lacunas relevantes detectadas"
    return f"{prefix}: combinacao encontrada em {matched_text}. Pontos para observar: {missing_text}."


class HeuristicMatcher:
    def match(self, resume_text: str, jobs: list[JobPosting]) -> list[MatchResult]:
        resume_keywords = extract_keywords(resume_text, limit=30)
        resume_text_lower = resume_text.lower()
        results: list[MatchResult] = []

        for job in jobs:
            job_text = " ".join(
                [
                    job.title,
                    job.category,
                    job.company_name,
                    job.description_preview,
                    job.candidate_required_location,
                ]
            ).lower()
            matched_keywords = [keyword for keyword in resume_keywords if keyword in job_text]
            missing_keywords = [keyword for keyword in resume_keywords[:12] if keyword not in job_text]

            overlap_score = min(len(matched_keywords) * 11, 70)
            seniority_bonus = 10 if any(term in resume_text_lower for term in ("senior", "pleno", "lead")) and any(
                term in job_text for term in ("senior", "lead", "principal")
            ) else 0
            title_bonus = 20 if any(word in job_text for word in tokenize(" ".join(resume_keywords[:6]))) else 0

            score = min(overlap_score + seniority_bonus + title_bonus, 100)

            results.append(
                MatchResult(
                    job=job,
                    score=score,
                    matched_keywords=matched_keywords,
                    missing_keywords=missing_keywords,
                    reason=build_reason(score, matched_keywords, missing_keywords),
                )
            )

        return sorted(results, key=lambda item: item.score, reverse=True)
