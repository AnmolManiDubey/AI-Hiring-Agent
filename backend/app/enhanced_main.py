import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints, model_validator
from typing import Annotated

from .core.ai import groq_model
from .core.enhanced_outreach import generate_outreach_enhanced
from .core.enhanced_scoring import score_candidates_enhanced, score_candidates_fast
from .core.sourcing import EnhancedLinkedInSourcingAgent, SearchError

app = FastAPI(title="LinkedIn Sourcing Agent API", version="2.2.0")

origins = os.getenv("FRONTEND_ORIGINS", "https://ai-hiring-agent.vercel.app")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in origins.split(",") if origin.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# The Hugging Face Space can host the API by itself.
app_path = Path(__file__).resolve().parent
frontend_path = next(
    (path for path in (app_path.parent.parent / "frontend", app_path.parent / "frontend")
     if (path / "index.html").is_file()),
    None,
)
if frontend_path:
    app.mount("/static", StaticFiles(directory=frontend_path), name="static")

agent = EnhancedLinkedInSourcingAgent()


class JobDescription(BaseModel):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]


SearchPhrase = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class SearchCriteria(BaseModel):
    role: SearchPhrase | None = None
    skills: list[SearchPhrase] = Field(default_factory=list, max_length=6)
    location: SearchPhrase | None = None
    seniority: SearchPhrase | None = None

    def search_phrases(self):
        return [phrase for phrase in (self.seniority, self.role, self.location, *self.skills) if phrase]


class SearchRequest(BaseModel):
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10000)] = ""
    profile_count: int = Field(default=10, ge=1, le=30)
    criteria: SearchCriteria = Field(default_factory=SearchCriteria)

    @model_validator(mode="after")
    def require_job_input(self):
        if not self.description and not (self.criteria.role or self.criteria.skills):
            raise ValueError("Enter a job description, role, or skill.")
        return self

    def job_context(self):
        phrases = self.criteria.search_phrases()
        if not phrases:
            return self.description
        criteria = f"Search criteria: {', '.join(phrases)}"
        return f"{criteria}\n\n{self.description}".strip()


class CandidateResponse(BaseModel):
    name: str
    linkedin_url: str
    headline: str
    title: str = ""
    education: list[str] = Field(default_factory=list)
    companies: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    experience_years: int = 0
    location: str = ""
    role_level: str = ""
    industry: str = ""


class ScoredCandidate(CandidateResponse):
    score: float
    breakdown: dict[str, float]
    reasoning: dict[str, str] = Field(default_factory=dict)


class OutreachMessage(BaseModel):
    candidate: str
    message: str
    score: float = 0
    linkedin_url: str = ""


class PipelineResponse(BaseModel):
    candidates: list[CandidateResponse]
    scored_candidates: list[ScoredCandidate]
    outreach_messages: list[OutreachMessage]


def find_candidates(request: SearchRequest, use_ai: bool):
    try:
        criteria = request.criteria
        broader_phrases = [phrase for phrase in (criteria.seniority, criteria.role, criteria.location) if phrase]
        return agent.search_linkedin(
            request.description,
            use_ai_analysis=use_ai,
            num_results=request.profile_count,
            search_phrases=criteria.search_phrases(),
            broader_phrases=broader_phrases if criteria.role and criteria.skills else [],
            supplement_description=not (criteria.role or criteria.skills),
        )
    except SearchError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from None


@app.get("/")
def root():
    return {"message": "LinkedIn Sourcing Agent API", "docs": "/docs"}


@app.get("/frontend", include_in_schema=False)
def serve_frontend():
    if frontend_path is None:
        raise HTTPException(404, "Frontend files are unavailable on this deployment.")
    return FileResponse(frontend_path / "index.html")


@app.post("/search", response_model=list[CandidateResponse])
def search_candidates(request: SearchRequest):
    return find_candidates(request, use_ai=True)


@app.post("/search-fast", response_model=list[CandidateResponse])
def search_candidates_fast(request: SearchRequest):
    return find_candidates(request, use_ai=False)


@app.post("/score", response_model=list[ScoredCandidate])
def score_candidates_endpoint(job: JobDescription, candidates: list[CandidateResponse]):
    return score_candidates_enhanced([candidate.model_dump() for candidate in candidates], job.description)


@app.post("/score-fast", response_model=list[ScoredCandidate])
def score_candidates_fast_endpoint(job: JobDescription, candidates: list[CandidateResponse]):
    return score_candidates_fast([candidate.model_dump() for candidate in candidates], job.description)


@app.post("/outreach", response_model=list[OutreachMessage])
def generate_outreach_endpoint(job: JobDescription, scored_candidates: list[ScoredCandidate]):
    return generate_outreach_enhanced(
        [candidate.model_dump() for candidate in scored_candidates], job.description
    )


@app.post("/full-pipeline", response_model=PipelineResponse)
def full_pipeline(request: SearchRequest):
    candidates = find_candidates(request, use_ai=True)
    if not candidates:
        return {"candidates": [], "scored_candidates": [], "outreach_messages": []}
    job_context = request.job_context()
    scored = score_candidates_enhanced(candidates, job_context)
    messages = generate_outreach_enhanced(scored[:5], job_context)
    return {"candidates": candidates, "scored_candidates": scored, "outreach_messages": messages}


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "version": app.version,
        "search_provider": agent.provider or None,
        "search_configured": agent.search_configured,
        "google_available": agent.google_configured,
        "groq_available": agent.groq_client is not None,
        "groq_model": groq_model() if agent.groq_client else None,
    }
