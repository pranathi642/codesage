from google.genai import types
from pydantic import BaseModel

from app.database import get_onboarding
from app.services.answer_generator import _format_evidence, call_gemini
from app.services.evidence_verifier import check_citations, extract_citations
from app.services.hybrid_search import hybrid_search
from app.services.vector_store import get_all_chunks


class QuizQuestion(BaseModel):
    question: str
    options: list[str]
    correct_index: int
    why: str


class Lesson(BaseModel):
    explanation: str
    quiz: list[QuizQuestion]


LESSON_PROMPT = """You are CodeSage, a patient tutor teaching a developer one step of an onboarding roadmap.
Use ONLY the code evidence provided.

Write two things:
1. explanation: 150 to 250 words in short paragraphs and plain language, pitched at the developer's level.
   Explain what the code in this step does and what to notice when reading it. After each claim cite
   the evidence like [path/to/file.py:12-30], using the line numbers shown. Never invent code.
2. quiz: exactly 3 multiple-choice questions that check understanding of THIS step.
   Each has exactly 4 options, correct_index (0 to 3) and why (one sentence pointing to the code).
   Questions must be answerable from the evidence. Wrong options should be plausible but clearly wrong
   given the evidence. Vary which position holds the correct answer."""


def _step_chunks(repo_id: str, step: dict, limit: int = 8) -> list[dict]:
    """Pick the evidence for a step: its key files first, then a few topic matches."""
    all_chunks = get_all_chunks(repo_id)
    selected, seen = [], set()

    def add(chunk: dict) -> None:
        if chunk["id"] not in seen and len(selected) < limit:
            seen.add(chunk["id"])
            selected.append(chunk)

    for key_file in step["key_files"]:
        focus = key_file["look_for"].lower()
        in_file = sorted(
            (c for c in all_chunks if c["file_path"] == key_file["path"]),
            key=lambda c: c["start_line"],
        )
        matching = [
            c for c in in_file
            if c["symbol_type"] != "imports" and len(c["symbol"]) >= 3 and c["symbol"].lower() in focus
        ]
        for chunk in (matching or in_file)[:3]:   # fall back to the start of the file
            add(chunk)

    for chunk in hybrid_search(repo_id, f"{step['title']} {step['goal']}", top_k=4):
        add(chunk)
    return selected


def generate_lesson(user_id: int, repo_id: str, step_id: int) -> dict:
    record = get_onboarding(user_id, repo_id)
    step = next(s for s in record["roadmap"]["steps"] if s["id"] == step_id)
    chunks = _step_chunks(repo_id, step)

    prompt = (
        f"STEP TITLE: {step['title']}\nSTEP GOAL: {step['goal']}\n"
        f"DEVELOPER LEVEL: {record['level']}\n\nEVIDENCE:\n\n{_format_evidence(chunks)}"
    )
    config = types.GenerateContentConfig(
        system_instruction=LESSON_PROMPT,
        temperature=0.3,
        response_mime_type="application/json",
        response_schema=Lesson,
    )
    try:
        lesson = Lesson.model_validate_json(call_gemini(prompt, config)).model_dump()
    except ValueError:
        raise RuntimeError("The AI returned an invalid lesson. Please try again.")

    # Keep only well-formed quiz questions
    quiz = [
        q for q in lesson["quiz"]
        if len(q["options"]) == 4 and 0 <= q["correct_index"] <= 3
    ]

    # Deterministic check: do the explanation's citations point to evidence we really gave the model?
    checked, _ = check_citations(extract_citations(lesson["explanation"]), chunks)

    return {
        "step_id": step_id,
        "title": step["title"],
        "level": record["level"],
        "explanation": lesson["explanation"],
        "quiz": quiz,
        "citations": {
            "total": len(checked),
            "verified": sum(1 for c in checked if c["status"] == "verified"),
            "details": checked,
        },
        "sources": [
            {
                "file_path": c["file_path"], "start_line": c["start_line"], "end_line": c["end_line"],
                "symbol": c["symbol"], "symbol_type": c["symbol_type"], "content": c["content"],
            }
            for c in chunks
        ],
    }