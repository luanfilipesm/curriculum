from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class CandidateProfile:
    full_name: str
    email: str
    phone: str
    location: str
    linkedin_url: str = ""
    portfolio_url: str = ""
    website_url: str = ""
    current_company: str = ""
    current_title: str = ""
    years_of_experience: str = ""
    notice_period: str = ""
    salary_expectation: str = ""
    work_authorization: str = "yes"
    requires_visa_sponsorship: str = "no"
    willing_to_relocate: str = "no"
    cover_letter: str = ""
    default_custom_answers: dict[str, str] = field(default_factory=dict)


def load_candidate_profile(path: str | Path) -> CandidateProfile:
    profile_path = Path(path)
    if not profile_path.exists():
        raise FileNotFoundError(
            f"Arquivo de perfil nao encontrado em {profile_path}. "
            "Crie candidate_profile.json a partir de candidate_profile.example.json."
        )

    with profile_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    return CandidateProfile(**payload)
