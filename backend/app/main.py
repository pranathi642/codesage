from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.auth import router as auth_router
from app.database import (
    get_onboarding, get_repository, init_db, link_repository,
    list_user_repositories, set_step_completed, upsert_repository, user_has_repository,
)
from app.services.answer_generator import generate_answer
from app.services.evidence_verifier import verify_answer
from app.services.github_loader import parse_github_url
from app.services.hybrid_search import hybrid_search
from app.services.lesson_generator import generate_lesson
from app.services.onboarding_generator import generate_roadmap, onboarding_view
from app.services.overview_generator import generate_overview
from app.services.pipeline import index_repository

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

app.include_router(auth_router)

init_db()


class RepositoryRequest(BaseModel):
    url: str


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class OnboardingRequest(BaseModel):
    level: Literal["beginner", "intermediate", "experienced"]
    familiar_with: str = Field(default="", max_length=300)


class StepProgress(BaseModel):
    completed: bool


def _public(repo: dict) -> dict:
    """Hide the (large) README text from API responses; the server uses it internally."""
    return {key: value for key, value in repo.items() if key != "readme"}


def _get_user_repository(repo_id: str, user: dict) -> dict:
    """The repository must exist AND belong to this user. Otherwise: 404, as if it didn't exist."""
    repo = get_repository(repo_id) if user_has_repository(user["id"], repo_id) else None
    if repo is None:
        raise HTTPException(status_code=404, detail="Repository not found.")
    return repo


def _get_ready_repository(repo_id: str, user: dict) -> dict:
    repo = _get_user_repository(repo_id, user)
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
def add_repository(
    request: RepositoryRequest,
    background_tasks: BackgroundTasks,
    user: dict = Depends(get_current_user),
):
    try:
        owner, name = parse_github_url(request.url)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    repo_id = f"{owner}__{name}".lower()
    existing = get_repository(repo_id)

    # Already indexed (or being indexed) by someone: no need to do the work again, just link it to this user
    if existing and existing["status"] != "failed":
        link_repository(user["id"], repo_id)
        return _public(existing)

    upsert_repository(repo_id, owner, name, f"https://github.com/{owner}/{name}")
    link_repository(user["id"], repo_id)
    background_tasks.add_task(index_repository, repo_id, request.url)
    return _public(get_repository(repo_id))


@app.get("/repositories")
def get_repositories(user: dict = Depends(get_current_user)):
    return [_public(r) for r in list_user_repositories(user["id"])]


@app.get("/repositories/{repo_id}")
def get_repository_status(repo_id: str, user: dict = Depends(get_current_user)):
    return _public(_get_user_repository(repo_id, user))


@app.post("/repositories/{repo_id}/ask")
def ask_question(repo_id: str, request: AskRequest, user: dict = Depends(get_current_user)):
    _get_ready_repository(repo_id, user)

    chunks = hybrid_search(repo_id, request.question, top_k=8)

    try:
        answer = generate_answer(request.question, chunks)
    except RuntimeError as error:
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
def get_overview(repo_id: str, refresh: bool = False, user: dict = Depends(get_current_user)):
    """Return the saved overview, or generate it the first time (or when refresh=true)."""
    repo = _get_ready_repository(repo_id, user)
    if repo["overview"] and not refresh:
        return repo["overview"]
    try:
        return generate_overview(repo_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=410, detail=str(error))
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error))


@app.post("/repositories/{repo_id}/onboarding")
def create_onboarding(repo_id: str, request: OnboardingRequest, user: dict = Depends(get_current_user)):
    """Generate this user's roadmap for the repository (replaces their earlier one and resets progress)."""
    _get_ready_repository(repo_id, user)
    try:
        record = generate_roadmap(user["id"], repo_id, request.level, request.familiar_with.strip())
    except FileNotFoundError as error:
        raise HTTPException(status_code=410, detail=str(error))
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error))
    return onboarding_view(record)


@app.get("/repositories/{repo_id}/onboarding")
def read_onboarding(repo_id: str, user: dict = Depends(get_current_user)):
    _get_ready_repository(repo_id, user)
    record = get_onboarding(user["id"], repo_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No onboarding roadmap yet for this repository.")
    return onboarding_view(record)


@app.put("/repositories/{repo_id}/onboarding/steps/{step_id}")
def update_step(
    repo_id: str, step_id: int, request: StepProgress, user: dict = Depends(get_current_user)
):
    _get_ready_repository(repo_id, user)
    record = get_onboarding(user["id"], repo_id)
    if record is None or step_id not in {s["id"] for s in record["roadmap"]["steps"]}:
        raise HTTPException(status_code=404, detail="Step not found.")
    set_step_completed(user["id"], repo_id, step_id, request.completed)
    return onboarding_view(get_onboarding(user["id"], repo_id))


@app.post("/repositories/{repo_id}/onboarding/steps/{step_id}/lesson")
def step_lesson(repo_id: str, step_id: int, user: dict = Depends(get_current_user)):
    """Teach one roadmap step: a grounded explanation plus a short quiz."""
    _get_ready_repository(repo_id, user)
    record = get_onboarding(user["id"], repo_id)
    if record is None or step_id not in {s["id"] for s in record["roadmap"]["steps"]}:
        raise HTTPException(status_code=404, detail="Step not found.")
    try:
        return generate_lesson(user["id"], repo_id, step_id)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error))