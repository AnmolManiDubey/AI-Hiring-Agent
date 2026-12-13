import html
import json
import logging
import os
import re
from urllib.parse import urlsplit

import httpx

from .ai import groq_client, groq_model

logger = logging.getLogger(__name__)
PROFILE_PATH = re.compile(r"/in/([\w%-]+)/?", re.IGNORECASE)
BRAVE_PROFILE_GOGGLE = "/in/$boost=10,site=linkedin.com"
QUERY_WORD = re.compile(r"[\w+#][\w.+#/-]*")
QUERY_STOP_WORDS = set(
    "a an and are as at be by for from have hiring in is looking must of on or our "
    "recruiting required requirements role seeking that the this to want we who will "
    "with work years you your experience team company responsible skills working".split()
)


class SearchError(RuntimeError):
    def __init__(self, status_code, message):
        super().__init__(message)
        self.status_code = status_code


class EnhancedLinkedInSourcingAgent:
    def __init__(self):
        self.google_key = os.getenv("GOOGLE_API_KEY", "").strip()
        self.google_engine = os.getenv("GOOGLE_SEARCH_ENGINE_ID", "").strip()
        self.brave_key = os.getenv("BRAVE_SEARCH_API_KEY", "").strip()
        self.provider = os.getenv("SEARCH_PROVIDER", "").strip().lower()
        if not self.provider:
            self.provider = "brave" if self.brave_key else "google" if self.google_configured else ""
        self.groq_client = groq_client()

    @property
    def google_configured(self):
        return bool(self.google_key and self.google_engine)

    @property
    def search_configured(self):
        return (self.provider == "brave" and bool(self.brave_key)) or (
            self.provider == "google" and self.google_configured
        )

    def _query_terms(self, description, use_ai):
        if use_ai and self.groq_client:
            try:
                response = self.groq_client.chat.completions.create(
                    model=groq_model(),
                    messages=[
                        {"role": "system", "content": (
                            "Extract up to five short phrases from the job description for finding "
                            "public professional profiles. Prioritize title, required skills, and location. "
                            "Return a JSON object with a terms array of strings copied from the input."
                        )},
                        {"role": "user", "content": description},
                    ],
                    response_format={"type": "json_object"},
                    max_completion_tokens=512,
                )
                phrases = json.loads(response.choices[0].message.content)["terms"]
                if isinstance(phrases, list):
                    grounded = [
                        " ".join(QUERY_WORD.findall(phrase))
                        for phrase in phrases[:5]
                        if isinstance(phrase, str) and 0 < len(phrase) <= 55
                        and phrase.lower() in description.lower()
                    ]
                    if any(grounded):
                        return " ".join(filter(None, grounded))[:300]
            except Exception as error:
                logger.info("Groq search term extraction failed (%s)", type(error).__name__)

        words = [
            word.strip("./-") for word in QUERY_WORD.findall(description.lower())
            if word.strip("./-") not in QUERY_STOP_WORDS and any(char.isalpha() for char in word)
        ]
        return " ".join(list(dict.fromkeys(words))[:8])[:300]

    def _fetch_page(self, client, query, page):
        label = "Brave Search" if self.provider == "brave" else "Google Custom Search"
        try:
            if self.provider == "brave":
                response = client.get(
                    "https://api.search.brave.com/res/v1/web/search",
                    params={
                        "q": query, "count": 20, "offset": page, "country": "ALL",
                        "result_filter": "web", "text_decorations": "false",
                        "goggles": BRAVE_PROFILE_GOGGLE,
                    },
                    headers={"X-Subscription-Token": self.brave_key},
                )
            else:
                response = client.get(
                    "https://customsearch.googleapis.com/customsearch/v1",
                    params={"q": query, "cx": self.google_engine, "num": 10, "start": 1 + page * 10},
                    headers={"X-Goog-Api-Key": self.google_key},
                )
        except httpx.TimeoutException:
            raise SearchError(504, f"{label} timed out. Please retry.") from None
        except httpx.RequestError:
            raise SearchError(502, f"Could not reach {label}. Please retry.") from None

        if response.status_code in {401, 403}:
            raise SearchError(503, f"{label} denied access. Check the API key, quota, and API access.")
        if response.status_code == 429:
            raise SearchError(503, f"{label} rate limit or quota reached. Please retry later.")
        if response.status_code == 400:
            raise SearchError(502, f"{label} rejected the request. Check the search provider configuration.")
        if not response.is_success:
            raise SearchError(502, f"{label} is unavailable. Please retry.")

        try:
            payload = response.json()
            if self.provider == "brave":
                items = (payload.get("web") or {}).get("results", [])
                more = bool((payload.get("query") or {}).get("more_results_available", False))
            else:
                items = payload.get("items", [])
                more = bool(payload.get("queries", {}).get("nextPage"))
            if not isinstance(items, list):
                raise ValueError("Invalid search results")
        except (ValueError, AttributeError):
            raise SearchError(502, f"{label} returned an invalid response. Please retry.") from None
        return items, more

    @staticmethod
    def _candidate(item):
        if not isinstance(item, dict):
            return None
        raw_url = item.get("url") or item.get("link")
        if not isinstance(raw_url, str):
            return None
        try:
            url = urlsplit(raw_url)
        except ValueError:
            return None
        host = url.hostname or ""
        profile = PROFILE_PATH.fullmatch(url.path)
        if url.scheme != "https" or not profile or not (
            host == "linkedin.com" or host.endswith(".linkedin.com")
        ):
            return None

        slug = profile[1]
        title = html.unescape(str(item.get("title") or ""))
        snippet = html.unescape(str(item.get("description") or item.get("snippet") or ""))
        name = re.split(r"\s+(?:[-–—]|\|)\s+", title, maxsplit=1)[0].strip()
        if not name or name.lower() == "linkedin":
            name = slug.replace("-", " ").replace("_", " ").title()
        return {
            "name": name,
            "linkedin_url": f"https://www.linkedin.com/in/{slug}",
            "headline": snippet or title,
            "title": title,
        }

    def _enrich(self, candidate):
        if not self.groq_client:
            return
        evidence = f"{candidate['title']}\n{candidate['headline']}"
        try:
            response = self.groq_client.chat.completions.create(
                model=groq_model(),
                messages=[
                    {"role": "system", "content": (
                        "Extract facts explicitly stated in the profile excerpt. Return a JSON object "
                        "with education, companies, and skills as arrays and location, role_level, "
                        "and industry as strings. Copy exact phrases. Omit unknown fields."
                    )},
                    {"role": "user", "content": evidence[:3000]},
                ],
                response_format={"type": "json_object"},
                max_completion_tokens=512,
            )
            extracted = json.loads(response.choices[0].message.content)
            evidence_lower = evidence.lower()
            for field in ("education", "companies", "skills"):
                values = extracted.get(field)
                if isinstance(values, list):
                    candidate[field] = [
                        value for value in values[:10]
                        if isinstance(value, str) and value.strip() and value.lower() in evidence_lower
                    ]
            for field in ("location", "role_level", "industry"):
                value = extracted.get(field)
                if isinstance(value, str) and value.strip() and value.lower() in evidence_lower:
                    candidate[field] = value
        except Exception as error:
            logger.info("Groq profile extraction failed (%s)", type(error).__name__)

    def search_linkedin(
        self, job_description, use_ai_analysis=True, num_results=10, *,
        search_phrases=(), broader_phrases=(), supplement_description=False,
    ):
        if not self.search_configured:
            raise SearchError(503, "Search provider is not configured. Set a Brave API key or Google API key and search engine ID.")
        if search_phrases:
            description_terms = self._query_terms(job_description, use_ai_analysis) if supplement_description else ""
            terms = " ".join(QUERY_WORD.findall(" ".join([*search_phrases, description_terms]).lower()))[:300]
        else:
            terms = self._query_terms(job_description, use_ai_analysis)
        if not terms:
            raise SearchError(422, "Enter a job title or skills to search for.")
        site = "linkedin.com" if self.provider == "brave" else "linkedin.com/in/"
        queries = [(f"site:{site} {terms}", 3)]
        if broader_phrases:
            shorter_terms = " ".join(QUERY_WORD.findall(" ".join(broader_phrases).lower()))[:300]
        elif not search_phrases and self.provider == "brave":
            shorter_terms = " ".join(terms.split()[:4])
        else:
            shorter_terms = ""
        if shorter_terms and shorter_terms != terms:
            queries.append((f"site:{site} {shorter_terms}", 1))

        candidates = {}
        with httpx.Client(timeout=8.0) as client:
            for query, page_limit in queries:
                for page in range(page_limit):
                    items, more = self._fetch_page(client, query, page)
                    for item in items:
                        candidate = self._candidate(item)
                        if candidate:
                            candidates.setdefault(candidate["linkedin_url"].lower(), candidate)
                            if len(candidates) >= num_results:
                                break
                    if len(candidates) >= num_results or not more:
                        break
                if candidates:
                    break

        results = list(candidates.values())
        if use_ai_analysis:
            for candidate in results[:3]:
                self._enrich(candidate)
        return results
