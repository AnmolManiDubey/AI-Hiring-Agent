import os
import unittest
from unittest.mock import Mock, patch

import httpx
from fastapi.testclient import TestClient

from backend.app import enhanced_main
from backend.app.core import sourcing
from backend.app.core.enhanced_scoring import score_candidates_enhanced


class SearchTests(unittest.TestCase):
    def setUp(self):
        groq_env = patch.dict(os.environ, {"GROQ_API_KEY": ""})
        groq_env.start()
        self.addCleanup(groq_env.stop)
        self.client = TestClient(enhanced_main.app)
        self.payload = {"description": "Python engineer in Delhi", "profile_count": 2}

    def agent(self, **env):
        with patch.dict(os.environ, env, clear=True):
            return sourcing.EnhancedLinkedInSourcingAgent()

    def test_missing_credentials_is_an_error_across_search_modes(self):
        with patch.object(enhanced_main, "agent", self.agent()):
            for endpoint in ("/search", "/search-fast", "/full-pipeline"):
                response = self.client.post(endpoint, json=self.payload)
                self.assertEqual(response.status_code, 503)
                self.assertIn("not configured", response.json()["detail"])

    def test_bad_request_is_rejected_before_sourcing(self):
        for payload in ({"description": "   "}, {"description": "Python", "profile_count": 31}):
            self.assertEqual(self.client.post("/search-fast", json=payload).status_code, 422)

    def test_explicit_criteria_replace_prose_and_keep_location_on_retry(self):
        agent = self.agent(BRAVE_SEARCH_API_KEY="fixture")
        agent.groq_client = Mock()
        profile = {"url": "https://linkedin.com/in/test-person", "title": "Test Person"}
        criteria = {"role": "Backend Engineer", "location": "Delhi", "seniority": "Senior", "skills": ["Django"]}
        with patch.object(enhanced_main, "agent", agent), patch.object(
            agent, "_fetch_page", side_effect=[([], False), ([profile], False)]
        ) as fetch:
            response = self.client.post("/search", json={"description": "Old role in Toronto", "criteria": criteria})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["name"], "Test Person")
        self.assertEqual([call.args[1:] for call in fetch.call_args_list], [
            ("site:linkedin.com senior backend engineer delhi django", 0),
            ("site:linkedin.com senior backend engineer delhi", 0),
        ])
        prompt_calls = agent.groq_client.chat.completions.create.call_args_list
        self.assertEqual(len(prompt_calls), 1)  # Only profile enrichment uses Groq.

    def test_role_only_pipeline_passes_job_context_to_scoring_and_outreach(self):
        agent = self.agent(BRAVE_SEARCH_API_KEY="fixture")
        profile = {"url": "https://linkedin.com/in/test-person", "title": "Test Person"}
        with patch.object(enhanced_main, "agent", agent), patch.object(
            agent, "_fetch_page", return_value=([profile], False)
        ), patch.object(enhanced_main, "score_candidates_enhanced", return_value=[]) as scoring, patch.object(
            enhanced_main, "generate_outreach_enhanced", return_value=[]
        ) as outreach:
            response = self.client.post("/full-pipeline", json={"criteria": {"role": "Software Engineer"}})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(scoring.call_args.args[1], "Search criteria: Software Engineer")
        outreach.assert_called_once_with([], "Search criteria: Software Engineer")

    def test_brave_paginates_and_accepts_only_unique_linkedin_people(self):
        agent = self.agent(BRAVE_SEARCH_API_KEY="fixture")
        agent.groq_client = Mock()
        real_client = httpx.Client

        def handle(request):
            self.assertEqual(request.headers["X-Subscription-Token"], "fixture")
            self.assertEqual(request.url.params["q"], "site:linkedin.com python engineer delhi")
            self.assertEqual(request.url.params["count"], "20")
            self.assertEqual(request.url.params["goggles"], "/in/$boost=10,site=linkedin.com")
            results = [
                {"url": "https://www.linkedin.com/company/fixture"},
                {"url": "https://example.com/in/not-a-profile"},
                {"url": "https://in.linkedin.com/in/test-person?trk=fixture", "title": "Test Person - Engineer"},
            ]
            first_page = request.url.params["offset"] == "0"
            if not first_page:
                results.append({"url": "https://linkedin.com/in/another-person", "title": "Another Person"})
            return httpx.Response(200, json={
                "query": {"more_results_available": first_page},
                "web": {"results": results},
            })

        with patch.object(sourcing.httpx, "Client", return_value=real_client(transport=httpx.MockTransport(handle))):
            results = agent.search_linkedin(self.payload["description"], use_ai_analysis=False, num_results=2)
        self.assertEqual([item["name"] for item in results], ["Test Person", "Another Person"])
        self.assertEqual(results[0]["linkedin_url"], "https://www.linkedin.com/in/test-person")
        agent.groq_client.chat.completions.create.assert_not_called()

    def test_brave_retries_long_query_that_only_returns_non_profiles(self):
        agent = self.agent(BRAVE_SEARCH_API_KEY="fixture")
        job_page = {"url": "https://www.linkedin.com/jobs/view/test-listing"}
        profile = {"url": "https://in.linkedin.com/in/test-person", "title": "Test Person"}

        with patch.object(agent, "_fetch_page", side_effect=[([job_page], False), ([profile], False)]) as fetch:
            results = agent.search_linkedin(
                "Python engineer Delhi Django PostgreSQL", use_ai_analysis=False, num_results=1
            )

        self.assertEqual([call.args[1:] for call in fetch.call_args_list], [
            ("site:linkedin.com python engineer delhi django postgresql", 0),
            ("site:linkedin.com python engineer delhi django", 0),
        ])
        self.assertEqual([result["name"] for result in results], ["Test Person"])

    def test_zero_results_stay_empty_across_pipeline(self):
        agent = self.agent(SEARCH_PROVIDER="google", GOOGLE_API_KEY="fixture", GOOGLE_SEARCH_ENGINE_ID="test")
        with patch.object(enhanced_main, "agent", agent), patch.object(agent, "_fetch_page", return_value=([], False)):
            self.assertEqual(self.client.post("/search", json=self.payload).json(), [])
            response = self.client.post("/full-pipeline", json=self.payload)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"candidates": [], "scored_candidates": [], "outreach_messages": []})

    def test_google_access_error_does_not_expose_key_or_return_samples(self):
        agent = self.agent(SEARCH_PROVIDER="google", GOOGLE_API_KEY="fixture", GOOGLE_SEARCH_ENGINE_ID="test")

        def handle(request):
            self.assertEqual(request.headers["X-Goog-Api-Key"], "fixture")
            self.assertEqual(request.url.params["cx"], "test")
            self.assertNotIn("fixture", str(request.url))
            return httpx.Response(403, json={"error": "fixture"})

        http = httpx.Client(transport=httpx.MockTransport(handle))
        with patch.object(sourcing.httpx, "Client", return_value=http), patch.object(enhanced_main, "agent", agent):
            response = self.client.post("/search-fast", json=self.payload)
        self.assertEqual(response.status_code, 503)
        self.assertIn("Google Custom Search denied access", response.json()["detail"])
        self.assertNotIn("fixture", response.text)

    def test_outreach_uses_highest_scoring_real_result(self):
        agent = self.agent(BRAVE_SEARCH_API_KEY="fixture")
        source = {"url": "https://linkedin.com/in/test-person", "title": "Test Person - Python Engineer"}
        with patch.object(enhanced_main, "agent", agent), patch.object(agent, "_fetch_page", return_value=([source], False)):
            response = self.client.post("/full-pipeline", json=self.payload)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["candidates"][0]["name"], "Test Person")
        self.assertEqual(result["outreach_messages"][0]["candidate"], "Test Person")

    def test_ai_scores_stay_attached_to_the_correct_candidate(self):
        candidates = [
            {"name": "First", "linkedin_url": "first", "skills": ["Python"]},
            {"name": "Second", "linkedin_url": "second", "skills": ["SQL"]},
        ]
        with patch("backend.app.core.enhanced_scoring.OptimizedScoring") as scoring:
            scorer = scoring.return_value
            scorer.score_candidate_basic.side_effect = [{"score": 4}, {"score": 8}]
            scorer.score_candidate_with_ai.side_effect = lambda candidate, _: {
                "score": 9 if candidate["name"] == "First" else 7
            }
            result = score_candidates_enhanced(candidates, self.payload["description"])
        self.assertEqual([candidate["name"] for candidate in result], ["First", "Second"])
        self.assertEqual(result[0]["skills"], ["Python"])


if __name__ == "__main__":
    unittest.main()
