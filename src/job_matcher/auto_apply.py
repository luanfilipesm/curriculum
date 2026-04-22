from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from src.job_matcher.ai import AIExplainer
from src.job_matcher.candidate_profile import CandidateProfile, load_candidate_profile
from src.job_matcher.config import AppConfig
from src.job_matcher.models import JobPosting


class AutoApplyService:
    def __init__(self) -> None:
        self.config = AppConfig()
        self.ai_explainer = None
        if self.config.openai_api_key:
            self.ai_explainer = AIExplainer(self.config.openai_api_key, self.config.openai_model)

    def apply_to_jobs(
        self,
        jobs: list[dict],
        resume_path: str,
        profile_path: str | None = None,
    ) -> list[dict]:
        if not jobs:
            return []

        resolved_resume = Path(resume_path).expanduser().resolve()
        if not resolved_resume.exists():
            raise FileNotFoundError(f"Curriculo nao encontrado em {resolved_resume}")

        profile = load_candidate_profile(profile_path or self.config.candidate_profile_path)
        postings = [self._dict_to_job(job["job"]) for job in jobs if job["job"].get("auto_apply_supported")]

        results: list[dict] = []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=self.config.browser_headless)
            context = browser.new_context()
            page = context.new_page()

            for posting in postings:
                try:
                    if posting.portal == "greenhouse":
                        self._apply_greenhouse(page, posting, profile, resolved_resume)
                    elif posting.portal == "lever":
                        self._apply_lever(page, posting, profile, resolved_resume)
                    else:
                        raise RuntimeError("Portal nao suportado")
                    results.append({"title": posting.title, "company_name": posting.company_name, "status": "enviado"})
                except Exception as exc:
                    results.append(
                        {
                            "title": posting.title,
                            "company_name": posting.company_name,
                            "status": "falhou",
                            "detail": str(exc),
                        }
                    )

            context.close()
            browser.close()

        return results

    def _dict_to_job(self, payload: dict) -> JobPosting:
        return JobPosting(
            id=str(payload.get("id", "")),
            title=payload.get("title", ""),
            company_name=payload.get("company_name", ""),
            url=payload.get("url", ""),
            category=payload.get("category", ""),
            job_type=payload.get("job_type", ""),
            publication_date=payload.get("publication_date", ""),
            candidate_required_location=payload.get("candidate_required_location", ""),
            salary=payload.get("salary", ""),
            description=payload.get("description", payload.get("description_preview", "")),
            description_preview=payload.get("description_preview", ""),
            source=payload.get("source", "Remotive"),
            portal=payload.get("portal", "other"),
            auto_apply_supported=bool(payload.get("auto_apply_supported", False)),
        )

    def _goto_application_form(self, page, job: JobPosting) -> None:
        page.goto(job.url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(1200)
        for label in ("Apply for this job", "Apply Now", "Easy Apply", "Submit application"):
            locator = page.get_by_role("link", name=re.compile(label, re.I))
            if locator.count():
                locator.first.click()
                page.wait_for_timeout(1000)
                return
            button = page.get_by_role("button", name=re.compile(label, re.I))
            if button.count():
                button.first.click()
                page.wait_for_timeout(1000)
                return

    def _apply_greenhouse(self, page, job: JobPosting, profile: CandidateProfile, resume_path: Path) -> None:
        self._goto_application_form(page, job)
        self._fill_common_fields(page, profile)
        self._upload_resume(page, resume_path)
        self._fill_boolean_questions(page, profile)
        self._fill_long_answers(page, job, profile)
        self._submit(page)

    def _apply_lever(self, page, job: JobPosting, profile: CandidateProfile, resume_path: Path) -> None:
        self._goto_application_form(page, job)
        self._fill_common_fields(page, profile)
        self._upload_resume(page, resume_path)
        self._fill_boolean_questions(page, profile)
        self._fill_long_answers(page, job, profile)
        self._submit(page)

    def _fill_common_fields(self, page, profile: CandidateProfile) -> None:
        mapping = {
            "name": profile.full_name,
            "full name": profile.full_name,
            "first name": self._first_name(profile.full_name),
            "last name": self._last_name(profile.full_name),
            "email": profile.email,
            "phone": profile.phone,
            "location": profile.location,
            "city": profile.location,
            "linkedin": profile.linkedin_url,
            "portfolio": profile.portfolio_url or profile.website_url,
            "website": profile.website_url or profile.portfolio_url,
            "current company": profile.current_company,
            "current title": profile.current_title,
        }

        inputs = page.locator("input")
        count = inputs.count()
        for index in range(count):
            input_el = inputs.nth(index)
            field_key = self._describe_field(page, input_el)
            if not field_key:
                continue
            value = self._resolve_value(field_key, mapping)
            if not value:
                continue
            input_type = (input_el.get_attribute("type") or "").lower()
            if input_type in {"hidden", "file", "checkbox", "radio", "submit"}:
                continue
            try:
                input_el.fill(value)
            except Exception:
                continue

    def _upload_resume(self, page, resume_path: Path) -> None:
        file_inputs = page.locator("input[type='file']")
        if not file_inputs.count():
            raise RuntimeError("Nao encontrei campo para anexar o curriculo")
        file_inputs.first.set_input_files(str(resume_path))
        page.wait_for_timeout(1500)

    def _fill_boolean_questions(self, page, profile: CandidateProfile) -> None:
        selects = page.locator("select")
        for index in range(selects.count()):
            select = selects.nth(index)
            label = self._describe_field(page, select)
            if not label:
                continue
            desired = None
            lowered = label.lower()
            if "authorized" in lowered or "work authorization" in lowered or "legally" in lowered:
                desired = profile.work_authorization
            elif "sponsor" in lowered or "visa" in lowered:
                desired = profile.requires_visa_sponsorship
            elif "relocate" in lowered:
                desired = profile.willing_to_relocate
            elif "experience" in lowered and profile.years_of_experience:
                desired = profile.years_of_experience
            elif "notice" in lowered and profile.notice_period:
                desired = profile.notice_period
            elif "salary" in lowered and profile.salary_expectation:
                desired = profile.salary_expectation

            if desired:
                self._select_best_option(select, desired)

        radio_groups = page.locator("fieldset")
        for index in range(radio_groups.count()):
            fieldset = radio_groups.nth(index)
            label = self._fieldset_label(fieldset).lower()
            if not label:
                continue
            desired = None
            if "authorized" in label or "legally" in label:
                desired = profile.work_authorization
            elif "sponsor" in label or "visa" in label:
                desired = profile.requires_visa_sponsorship
            elif "relocate" in label:
                desired = profile.willing_to_relocate
            if desired is not None:
                self._click_radio(fieldset, desired)

    def _fill_long_answers(self, page, job: JobPosting, profile: CandidateProfile) -> None:
        textareas = page.locator("textarea")
        for index in range(textareas.count()):
            textarea = textareas.nth(index)
            label = self._describe_field(page, textarea).lower()
            current_value = textarea.input_value().strip()
            if current_value:
                continue

            answer = ""
            if "cover letter" in label:
                answer = profile.cover_letter
            elif any(keyword in label for keyword in ("why", "motivation", "fit", "interested", "join")):
                answer = self._answer_custom_question(label, job, profile)

            if answer:
                textarea.fill(answer)

    def _submit(self, page) -> None:
        self._tick_checkboxes(page)
        submit_candidates = [
            page.get_by_role("button", name=re.compile(r"(submit|apply|send application)", re.I)),
            page.locator("button[type='submit']"),
            page.locator("input[type='submit']"),
        ]
        for candidate in submit_candidates:
            if candidate.count():
                try:
                    candidate.first.click(timeout=5000)
                    page.wait_for_timeout(2500)
                    return
                except PlaywrightTimeoutError:
                    continue
        raise RuntimeError("Nao encontrei botao de envio final")

    def _tick_checkboxes(self, page) -> None:
        checkboxes = page.locator("input[type='checkbox']")
        for index in range(checkboxes.count()):
            checkbox = checkboxes.nth(index)
            try:
                if not checkbox.is_checked():
                    checkbox.check(force=True)
            except Exception:
                continue

    def _describe_field(self, page, element) -> str:
        attrs = [
            element.get_attribute("name") or "",
            element.get_attribute("id") or "",
            element.get_attribute("placeholder") or "",
            element.get_attribute("aria-label") or "",
        ]
        joined = " ".join(item for item in attrs if item).strip()
        if joined:
            return joined

        element_id = element.get_attribute("id")
        if element_id:
            label = page.locator(f"label[for='{element_id}']")
            if label.count():
                return label.first.inner_text().strip()

        parent_label = element.locator("xpath=ancestor::label[1]")
        if parent_label.count():
            return parent_label.first.inner_text().strip()
        return ""

    def _resolve_value(self, field_key: str, mapping: dict[str, str]) -> str:
        lowered = field_key.lower()
        for key, value in mapping.items():
            if key in lowered and value:
                return value
        return ""

    def _select_best_option(self, select, desired: str) -> None:
        options = select.locator("option")
        best_value = None
        normalized_desired = desired.strip().lower()
        synonyms = {
            "yes": {"yes", "y", "true", "authorized", "i am authorized"},
            "no": {"no", "n", "false", "not at this time"},
        }
        acceptable = synonyms.get(normalized_desired, {normalized_desired})

        for index in range(options.count()):
            option = options.nth(index)
            label = (option.inner_text() or "").strip().lower()
            value = (option.get_attribute("value") or "").strip()
            if any(candidate in label for candidate in acceptable):
                best_value = value or option.inner_text()
                break
            if normalized_desired and normalized_desired in label:
                best_value = value or option.inner_text()
                break

        if best_value:
            select.select_option(best_value)

    def _fieldset_label(self, fieldset) -> str:
        legend = fieldset.locator("legend")
        if legend.count():
            return legend.first.inner_text().strip()
        return fieldset.inner_text().strip()[:200]

    def _click_radio(self, fieldset, desired: str) -> None:
        normalized = desired.strip().lower()
        labels = fieldset.locator("label")
        yes_aliases = {"yes", "y", "true"}
        no_aliases = {"no", "n", "false"}
        target_aliases = yes_aliases if normalized in yes_aliases else no_aliases if normalized in no_aliases else {normalized}
        for index in range(labels.count()):
            label = labels.nth(index)
            text = label.inner_text().strip().lower()
            if any(alias == text or alias in text for alias in target_aliases):
                label.click()
                return

    def _answer_custom_question(self, label: str, job: JobPosting, profile: CandidateProfile) -> str:
        normalized_label = label.strip().lower()
        for key, value in profile.default_custom_answers.items():
            if key.lower() in normalized_label:
                return value

        if self.ai_explainer:
            try:
                response = self.ai_explainer.client.responses.create(
                    model=self.ai_explainer.model,
                    input=(
                        "Responda em portugues com no maximo 500 caracteres.\n"
                        f"Pergunta: {label}\n"
                        f"Vaga: {job.title} na empresa {job.company_name}\n"
                        f"Categoria: {job.category}\n"
                        f"Resumo da vaga: {job.description_preview}\n"
                        f"Candidato: {profile.current_title}, experiencia {profile.years_of_experience} anos, "
                        f"local {profile.location}. Cover letter base: {profile.cover_letter}"
                    ),
                )
                return response.output_text.strip()
            except Exception:
                pass

        return profile.cover_letter[:500]

    def _first_name(self, full_name: str) -> str:
        return full_name.strip().split()[0] if full_name.strip() else ""

    def _last_name(self, full_name: str) -> str:
        parts = full_name.strip().split()
        return parts[-1] if len(parts) > 1 else ""
