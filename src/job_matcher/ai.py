from __future__ import annotations

from openai import OpenAI

from src.job_matcher.models import MatchResult


class AIExplainer:
    def __init__(self, api_key: str, model: str) -> None:
        self.client = OpenAI(api_key=api_key)
        self.model = model

    def enrich(self, resume_text: str, matches: list[MatchResult]) -> list[MatchResult]:
        if not matches:
            return matches

        for match in matches[:5]:
            prompt = f"""
            Voce esta avaliando compatibilidade entre curriculo e vaga.

            Curriculo:
            {resume_text[:4000]}

            Vaga:
            Titulo: {match.job.title}
            Empresa: {match.job.company_name}
            Categoria: {match.job.category}
            Local: {match.job.candidate_required_location}
            Descricao: {match.job.description_preview[:2000]}

            Retorne um paragrafo curto em portugues explicando:
            - por que a vaga combina ou nao
            - quais habilidades aparecem como ponto forte
            - qual principal lacuna existe
            """

            response = self.client.responses.create(
                model=self.model,
                input=prompt,
            )
            match.reason = response.output_text.strip()

        return matches
