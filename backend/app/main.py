from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from typing import Literal
from app.database import (
    get_onboarding, get_repository, init_db, list_repositories,
    set_step_completed, upsert_repository,
)
from app.services.answer_generator import generate_answer
from app.services.evidence_verifier import verify_answer
from app.services.github_loader import parse_github_url
from app.services.hybrid_search import hybrid_search
from app.services.pipeline import index_repository
from app.services.overview_generator import generate_overview
from app.services.onboarding_generator import generate_roadmap, onboarding_view
from app.services.lesson_generator import generate_lesson


app = FastAPI(
    title="CodeSage API",
    description="Codebase comprehension and developer onboarding system",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()


class RepositoryRequest(BaseModel):
    url: str


class AskRequest(BaseModel):
    # Field() adds validation rules: FastAPI rejects bad input with a 422 automatically
    question: str = Field(min_length=3, max_length=500)


def _public(repo: dict) -> dict:
    """Hide the (large) README text from API responses; the server uses it internally."""
    return {key: value for key, value in repo.items() if key != "readme"}


def _get_ready_repository(repo_id: str) -> dict:
    """Shared check: the repository must exist and be fully indexed."""
    repo = get_repository(repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found.")
    if repo["status"] != "ready":
        raise HTTPException(
            status_code=409,
            detail=f"This repository is not ready yet (status: {repo['status']}).",
        )
    return repo


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "CodeSage"}


@app.post("/repositories", status_code=202)
def add_repository(request: RepositoryRequest, background_tasks: BackgroundTasks):
    try:
        owner, name = parse_github_url(request.url)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    repo_id = f"{owner}__{name}".lower()
    existing = get_repository(repo_id)
    if existing and existing["status"] not in ("ready", "failed"):
        raise HTTPException(status_code=409, detail="This repository is already being indexed.")

    upsert_repository(repo_id, owner, name, f"https://github.com/{owner}/{name}")
    background_tasks.add_task(index_repository, repo_id, request.url)
    return _public(get_repository(repo_id))


@app.get("/repositories")
def get_repositories():
    return [_public(r) for r in list_repositories()]


@app.get("/repositories/{repo_id}")
def get_repository_status(repo_id: str):
    repo = get_repository(repo_id)
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found.")
    return _public(repo)


@app.post("/repositories/{repo_id}/ask")
def ask_question(repo_id: str, request: AskRequest):
    _get_ready_repository(repo_id)

    chunks = hybrid_search(repo_id, request.question, top_k=8)

    try:
        answer = generate_answer(request.question, chunks)
    except RuntimeError as error:
        # Gemini stayed unavailable after all retries
        raise HTTPException(status_code=503, detail=str(error))
    verification = verify_answer(answer, chunks)
    return {
        "question": request.question,
        "answer": answer,
        "verification": verification,
        "sources": [
            {
                "file_path": c["file_path"],
                "start_line": c["start_line"],
                "end_line": c["end_line"],
                "symbol": c["symbol"],
                "symbol_type": c["symbol_type"],
                "parent": c["parent"],
                "found_by": c["found_by"],
                "content": c["content"],
            }
            for c in chunks
        ],
    }


@app.get("/repositories/{repo_id}/overview")
def get_overview(repo_id: str, refresh: bool = False):
    """Return the saved overview, or generate it the first time (or when refresh=true)."""
    repo = _get_ready_repository(repo_id)
    if repo["overview"] and not refresh:
        return repo["overview"]
    try:
        return generate_overview(repo_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=410, detail=str(error))
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error))

    

class OnboardingRequest(BaseModel):
    level: Literal["beginner", "intermediate", "experienced"]
    familiar_with: str = Field(default="", max_length=300)


class StepProgress(BaseModel):
    completed: bool


@app.post("/repositories/{repo_id}/onboarding")
def create_onboarding(repo_id: str, request: OnboardingRequest):
    """Generate a roadmap for this repository (replaces any earlier one and resets progress)."""
    _get_ready_repository(repo_id)
    try:
        record = generate_roadmap(repo_id, request.level, request.familiar_with.strip())
    except FileNotFoundError as error:
        raise HTTPException(status_code=410, detail=str(error))
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error))
    return onboarding_view(record)


@app.get("/repositories/{repo_id}/onboarding")
def read_onboarding(repo_id: str):
    _get_ready_repository(repo_id)
    record = get_onboarding(repo_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No onboarding roadmap yet for this repository.")
    return onboarding_view(record)


@app.put("/repositories/{repo_id}/onboarding/steps/{step_id}")
def update_step(repo_id: str, step_id: int, request: StepProgress):
    _get_ready_repository(repo_id)
    record = get_onboarding(repo_id)
    if record is None or step_id not in {s["id"] for s in record["roadmap"]["steps"]}:
        raise HTTPException(status_code=404, detail="Step not found.")
    set_step_completed(repo_id, step_id, request.completed)
    return onboarding_view(get_onboarding(repo_id))



@app.post("/repositories/{repo_id}/onboarding/steps/{step_id}/lesson")
def step_lesson(repo_id: str, step_id: int):
    """Teach one roadmap step: a grounded explanation plus a short quiz."""
    _get_ready_repository(repo_id)
    record = get_onboarding(repo_id)
    if record is None or step_id not in {s["id"] for s in record["roadmap"]["steps"]}:
        raise HTTPException(status_code=404, detail="Step not found.")
    try:
        return generate_lesson(repo_id, step_id)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error))