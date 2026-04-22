from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from src.job_matcher.job_sources import ArbeitnowJobSource, CathoJobSource, CombinedJobSource, GupyJobSource, RemoteOkJobSource, RemotiveJobSource
from src.job_matcher.service import JobMatchService


def build_remotive_job(job_id: str, title: str, description: str, category: str = "Software Development") -> dict:
    return {
        "id": job_id,
        "title": title,
        "company_name": f"Company {job_id}",
        "url": f"https://jobs.example.com/{job_id}",
        "category": category,
        "job_type": "Full-Time",
        "publication_date": "2026-04-20T10:00:00",
        "candidate_required_location": "Worldwide",
        "salary": "",
        "description": description,
    }


def build_arbeitnow_job(job_id: str, title: str, description: str, tags: list[str] | None = None) -> dict:
    return {
        "slug": job_id,
        "title": title,
        "company_name": f"Arbeit Company {job_id}",
        "url": f"https://arbeit.example.com/{job_id}",
        "job_types": ["Full-time"],
        "location": "Berlin",
        "remote": True,
        "tags": tags or ["DevOps", "Cloud"],
        "created_at": "2026-04-20T11:00:00",
        "description": description,
    }


def build_remoteok_job(job_id: str, title: str, description: str, tags: list[str] | None = None) -> dict:
    return {
        "id": job_id,
        "position": title,
        "company": f"RemoteOK Company {job_id}",
        "url": f"https://remoteok.com/remote-jobs/{job_id}",
        "apply_url": f"https://remoteok.com/remote-jobs/{job_id}",
        "location": "Worldwide",
        "tags": tags or ["devops", "cloud"],
        "date": "2026-04-20T12:00:00+00:00",
        "salary_min": 70000,
        "salary_max": 120000,
        "description": description,
    }


def build_gupy_job(job_id: str, title: str, description: str) -> dict:
    return {
        "id": job_id,
        "name": title,
        "careerPageName": "Empresa Gupy",
        "description": description,
        "responsibilities": "Construir automacoes e pipelines.",
        "prerequisites": "Docker, AWS e CI/CD.",
        "departmentName": "Tecnologia",
        "type": "vacancy_type_effective",
        "publishedAt": "2026-04-20T12:00:00",
        "addressCity": "Sao Paulo",
        "addressStateShortName": "SP",
        "workplaceType": "remote",
        "salary": "A combinar",
    }


def build_catho_job(job_id: str, title: str, description: str) -> dict:
    return {
        "id": job_id,
        "title": title,
        "company": "Empresa Catho",
        "description": description,
        "category": "Tecnologia",
        "contractType": "CLT",
        "publishedAt": "2026-04-20",
        "city": "Sao Paulo",
        "state": "SP",
        "salary": "A combinar",
        "url": f"https://catho.example.com/{job_id}",
    }


class SearchTests(unittest.TestCase):
    @patch("src.job_matcher.job_sources.requests.get")
    def test_remotive_source_filters_by_query_relevance(self, mock_get: Mock) -> None:
        mock_get.return_value = Mock(
            status_code=200,
            raise_for_status=Mock(),
            json=Mock(
                return_value={
                    "jobs": [
                        build_remotive_job("1", "Senior Python Developer", "Python APIs and backend services"),
                        build_remotive_job("2", "Customer Support Representative", "Support tickets and retention", "Customer Support"),
                        build_remotive_job("3", "DevOps Engineer", "AWS Docker CI/CD automation"),
                    ]
                }
            ),
        )

        jobs = RemotiveJobSource().fetch_jobs("python developer", 5)

        self.assertEqual(jobs[0].title, "Senior Python Developer")
        self.assertGreater(jobs[0].search_relevance, 0)
        self.assertFalse(any(job.title == "Customer Support Representative" for job in jobs))

    @patch("src.job_matcher.job_sources.requests.get")
    def test_arbeitnow_source_filters_by_query_relevance(self, mock_get: Mock) -> None:
        mock_get.return_value = self._arbeitnow_response(
            [
                build_arbeitnow_job("1", "DevOps Engineer", "AWS Docker CI/CD Kubernetes", ["DevOps", "AWS"]),
                build_arbeitnow_job("2", "Marketing Specialist", "Demand generation and campaigns", ["Marketing"]),
            ]
        )

        jobs = ArbeitnowJobSource().fetch_jobs("devops", 5)

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "DevOps Engineer")
        self.assertEqual(jobs[0].source, "Arbeitnow")

    @patch("src.job_matcher.job_sources.requests.get")
    def test_arbeitnow_source_uses_related_devops_terms(self, mock_get: Mock) -> None:
        mock_get.return_value = self._arbeitnow_response(
            [
                build_arbeitnow_job("1", "Platform Engineer", "Terraform Kubernetes AWS automation", ["Cloud"]),
                build_arbeitnow_job("2", "Marketing Specialist", "Demand generation and campaigns", ["Marketing"]),
            ]
        )

        jobs = ArbeitnowJobSource().fetch_jobs("devops", 5)

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "Platform Engineer")

    @patch("src.job_matcher.job_sources.requests.get")
    def test_source_does_not_fallback_to_irrelevant_jobs_when_query_has_no_match(self, mock_get: Mock) -> None:
        mock_get.return_value = self._arbeitnow_response(
            [
                build_arbeitnow_job("1", "Marketing Specialist", "Demand generation and campaigns", ["Marketing"]),
            ]
        )

        jobs = ArbeitnowJobSource().fetch_jobs("delphi", 5)

        self.assertEqual(jobs, [])

    @patch("src.job_matcher.job_sources.requests.get")
    def test_remoteok_source_filters_by_query_relevance(self, mock_get: Mock) -> None:
        mock_get.return_value = Mock(
            status_code=200,
            raise_for_status=Mock(),
            json=Mock(
                return_value=[
                    {"last_updated": 1776787259, "legal": "terms"},
                    build_remoteok_job("1", "Platform DevOps Engineer", "Terraform Kubernetes AWS CI/CD", ["devops", "aws"]),
                    build_remoteok_job("2", "Product Designer", "Figma visual design", ["design"]),
                ]
            ),
        )

        jobs = RemoteOkJobSource().fetch_jobs("devops", 5)

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "Platform DevOps Engineer")
        self.assertEqual(jobs[0].source, "RemoteOK")

    @patch("src.job_matcher.job_sources.requests.get")
    def test_remotive_receives_search_parameter(self, mock_get: Mock) -> None:
        mock_get.return_value = Mock(
            status_code=200,
            raise_for_status=Mock(),
            json=Mock(return_value={"jobs": []}),
        )

        RemotiveJobSource().fetch_jobs("python developer", 5)

        self.assertEqual(mock_get.call_args.kwargs["params"], {"search": "python developer"})

    @patch("src.job_matcher.job_sources.requests.get")
    def test_arbeitnow_receives_search_parameter(self, mock_get: Mock) -> None:
        mock_get.return_value = self._arbeitnow_response([])

        ArbeitnowJobSource().fetch_jobs("devops", 5)

        self.assertEqual(mock_get.call_args.kwargs["params"]["search"], "devops")

    @patch("src.job_matcher.job_sources.requests.get")
    def test_remoteok_receives_tag_parameter(self, mock_get: Mock) -> None:
        mock_get.return_value = Mock(
            status_code=200,
            raise_for_status=Mock(),
            json=Mock(return_value=[{"last_updated": 1776787259}]),
        )

        RemoteOkJobSource().fetch_jobs("backend", 5)

        self.assertEqual(mock_get.call_args.kwargs["params"], {"tags": "backend"})

    def test_gupy_source_is_disabled_without_token(self) -> None:
        self.assertEqual(GupyJobSource(api_token="").fetch_jobs("devops", 5), [])

    @patch("src.job_matcher.job_sources.requests.get")
    def test_gupy_source_maps_authenticated_jobs(self, mock_get: Mock) -> None:
        mock_get.return_value = Mock(
            status_code=200,
            raise_for_status=Mock(),
            json=Mock(return_value={"results": [build_gupy_job("10", "Analista DevOps", "AWS Docker Kubernetes")]}),
        )

        jobs = GupyJobSource(api_token="token").fetch_jobs("devops", 5)

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "Analista DevOps")
        self.assertEqual(jobs[0].source, "Gupy")
        self.assertIn("portal.gupy.io", jobs[0].url)

    def test_catho_source_is_disabled_without_configuration(self) -> None:
        self.assertEqual(CathoJobSource(api_token="", api_url="").fetch_jobs("devops", 5), [])

    @patch("src.job_matcher.job_sources.requests.get")
    def test_catho_source_maps_configured_jobs(self, mock_get: Mock) -> None:
        mock_get.return_value = Mock(
            status_code=200,
            raise_for_status=Mock(),
            json=Mock(return_value={"data": [build_catho_job("20", "Engenheiro DevOps", "AWS Docker Kubernetes")]}),
        )

        jobs = CathoJobSource(api_token="token", api_url="https://api.catho.example/jobs").fetch_jobs("devops", 5)

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].title, "Engenheiro DevOps")
        self.assertEqual(jobs[0].source, "Catho")

    def test_combined_source_dedupes_by_url(self) -> None:
        remotive = Mock()
        arbeitnow = Mock()
        remotive.fetch_jobs.return_value = [
            RemotiveJobSource().fetch_jobs.__annotations__  # placeholder to keep linter quiet
        ]
        job_a = type("Job", (), {})()
        job_a.url = "https://same.example/job"
        job_a.title = "DevOps Engineer"
        job_a.company_name = "A"
        job_a.search_relevance = 6
        job_a.auto_apply_supported = False
        job_a.publication_date = "2026-04-20T10:00:00"

        job_b = type("Job", (), {})()
        job_b.url = "https://same.example/job"
        job_b.title = "DevOps Engineer"
        job_b.company_name = "A"
        job_b.search_relevance = 12
        job_b.auto_apply_supported = True
        job_b.publication_date = "2026-04-20T11:00:00"

        remotive.fetch_jobs.return_value = [job_a]
        arbeitnow.fetch_jobs.return_value = [job_b]

        source = CombinedJobSource()
        source.sources = [remotive, arbeitnow]
        jobs = source.fetch_jobs("devops", 10)

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].search_relevance, 12)

    @patch("src.job_matcher.job_sources.requests.get")
    def test_service_ranking_changes_with_search_query(self, mock_get: Mock) -> None:
        def fake_get(url: str, **_: object) -> Mock:
            if "arbeitnow" in url:
                return self._arbeitnow_response(
                    [
                        build_arbeitnow_job("4", "Cloud DevOps Engineer", "AWS Terraform Kubernetes", ["DevOps", "Cloud"]),
                        build_arbeitnow_job("5", "Backend Python Engineer", "Python FastAPI PostgreSQL", ["Python", "Backend"]),
                    ]
                )
            return Mock(
                status_code=200,
                raise_for_status=Mock(),
                json=Mock(
                    return_value={
                        "jobs": [
                            build_remotive_job("1", "Senior Python Developer", "Python FastAPI SQL APIs"),
                            build_remotive_job("2", "DevOps Engineer", "AWS Docker CI/CD Kubernetes"),
                            build_remotive_job("3", "iOS Developer", "Swift mobile applications"),
                        ]
                    }
                ),
            )

        mock_get.side_effect = fake_get

        service = JobMatchService()
        resume = "Experiencia com Python, FastAPI, SQL, AWS, Docker e CI/CD."

        python_matches = service.find_matches(None, resume, "python developer", limit=3, use_ai=False)
        devops_matches = service.find_matches(None, resume, "devops", limit=3, use_ai=False)

        self.assertIn(python_matches[0]["job"]["title"], {"Senior Python Developer", "Backend Python Engineer"})
        self.assertIn(devops_matches[0]["job"]["title"], {"DevOps Engineer", "Cloud DevOps Engineer"})

    def _arbeitnow_response(self, jobs: list[dict]) -> Mock:
        return Mock(
            status_code=200,
            raise_for_status=Mock(),
            json=Mock(return_value={"data": jobs}),
        )


if __name__ == "__main__":
    unittest.main()
