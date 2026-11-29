import json
from collections import defaultdict

from google.genai import types
from pydantic import BaseModel

from app.database import get_onboarding, get_repository, save_onboarding
from app.services.answer_generator import call_gemini
from app.services.github_loader import WORKSPACE_DIR
from app.services.hybrid_search import _is_test_path
from app.services.overview_generator import _path_is_real, generate_overview
from app.services.vector_store import get_all_chunks

STEP_COUNTS = {"beginner": "6 to 7", "intermediate": "4 to 5", "experienced": "3 to 4"}

LEVEL_GUIDANCE = {
    "beginner": "Assume little knowledge of this codebase's framework. Start with the README and the folder "
                "structure, use small steps, and explain concepts before details.",
    "intermediate": "Assume the developer knows the language. Skip basics and focus on architecture, "
                    "how the modules connect, and how data flows.",
    "experienced": "Assume a strong developer. Skip fundamentals and focus on the design, extension points, "
                   "and the trickiest parts of the code.",
}


class StepFile(BaseModel):
    path: str
    look_for: str


class OnboardingStep(BaseModel):
    title: str
    goal: str
    key_files: list[StepFile]
    starter_questions: list[str]
    estimated_minutes: int


class Roadmap(BaseModel):
    summary: str
    steps: list[OnboardingStep]


ROADMAP_PROMPT = """You are CodeSage. Create a guided onboarding roadmap that teaches a developer this repository.
Use ONLY the overview and code map provided.

Rules:
1. Create {count} steps, ordered from the big picture, to individual parts, to one complete flow.
   The last step must trace one complete feature or flow end to end.
2. Level guidance: {guidance}
3. Each step has: a short title, a goal (what the developer will understand afterwards),
   1 to 3 key_files, 2 or 3 starter_questions, and estimated_minutes (10 to 45).
4. key_files: copy paths exactly from the overview or code map. In look_for, name the real classes or
   functions to read, taken from the code map. Never invent paths or names.
5. starter_questions: questions this developer could ask a code Q&A assistant about THIS repository,
   answerable from the code.
6. If the developer says they already know an area, spend less time there and say so in the goal.
7. summary: two sentences describing the learning journey."""


def build_code_map(repo_id: str, overview: dict) -> str:
    """List the real classes/functions per important file, so the roadmap can name them."""
    symbols = defaultdict(dict)   # path -> {(kind, name): [start, end]}
    for c in get_all_chunks(repo_id):
        if c["symbol_type"] in ("class", "function", "method") and not _is_test_path(c["file_path"]):
            name = f"{c['parent']}.{c['symbol']}" if c["parent"] else c["symbol"]
            span = symbols[c["file_path"]].setdefault((c["symbol_type"], name), [c["start_line"], c["end_line"]])
            span[0] = min(span[0], c["start_line"])
            span[1] = max(span[1], c["end_line"])

    priority = [i["path"] for i in overview["entry_points"] + overview["important_files"]]
    first = [p for p in dict.fromkeys(priority) if p in symbols]
    rest = sorted((p for p in symbols if p not in first), key=lambda p: -len(symbols[p]))
    lines = []
    for path in (first + rest)[:12]:
        lines.append(path)
        for (kind, name), (start, end) in sorted(symbols[path].items(), key=lambda kv: kv[1][0])[:20]:
            lines.append(f"  - {kind} {name} (lines {start}-{end})")
    return "\n".join(lines)


def generate_roadmap(user_id: int, repo_id: str, level: str, familiar_with: str) -> dict:
    repo = get_repository(repo_id)
    root = WORKSPACE_DIR / f"{repo['owner']}__{repo['name']}"
    if not root.exists():
        raise FileNotFoundError("The repository files are missing on the server. Add the repository again.")

    overview = repo["overview"] or generate_overview(repo_id)
    overview_text = json.dumps({k: v for k, v in overview.items() if k != "dropped_paths"}, indent=1)

    context = (
        f"REPOSITORY: {repo['owner']}/{repo['name']}\n"
        f"DEVELOPER LEVEL: {level}\n"
        f"THE DEVELOPER ALREADY KNOWS: {familiar_with or '(not specified)'}\n\n"
        f"OVERVIEW:\n{overview_text}\n\n"
        f"CODE MAP (files with their real classes and functions):\n{build_code_map(repo_id, overview)}"
    )
    config = types.GenerateContentConfig(
        system_instruction=ROADMAP_PROMPT.format(count=STEP_COUNTS[level], guidance=LEVEL_GUIDANCE[level]),
        temperature=0.3,
        response_mime_type="application/json",
        response_schema=Roadmap,
    )
    try:
        roadmap = Roadmap.model_validate_json(call_gemini(context, config)).model_dump()
    except ValueError:
        raise RuntimeError("The AI returned an invalid roadmap. Please try again.")

    # Number the steps and drop any file path that does not really exist
    for number, step in enumerate(roadmap["steps"], start=1):
        step["id"] = number
        step["key_files"] = [f for f in step["key_files"] if _path_is_real(f["path"], root)]

    save_onboarding(user_id, repo_id, level, familiar_with, roadmap)
    return get_onboarding(user_id, repo_id)


def onboarding_view(record: dict) -> dict:
    """Shape the stored roadmap + progress for the frontend."""
    done = set(record["completed"])
    steps = [{**s, "completed": s["id"] in done} for s in record["roadmap"]["steps"]]
    return {
        "repo_id": record["repo_id"],
        "level": record["level"],
        "familiar_with": record["familiar_with"],
        "summary": record["roadmap"]["summary"],
        "steps": steps,
        "progress": {"completed": sum(s["completed"] for s in steps), "total": len(steps)},
    }