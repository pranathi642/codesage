from pathlib import Path

from google.genai import types
from pydantic import BaseModel

from app.database import get_repository, update_repository
from app.services.answer_generator import call_gemini
from app.services.github_loader import WORKSPACE_DIR
from app.services.hybrid_search import _is_test_path
from app.services.repo_scanner import EXCLUDED_DIRS, scan_repository

# The scanner skips these file types, so we look for them ourselves
DEPENDENCY_FILES = ["package.json", "requirements.txt", "pyproject.toml", "setup.py", "Pipfile"]
ENTRY_POINT_NAMES = {
    "main.py", "app.py", "manage.py", "wsgi.py", "__main__.py", "cli.py",
    "server.js", "index.js", "app.js", "main.js", "index.jsx", "main.jsx", "App.jsx",
}


class FileNote(BaseModel):
    path: str
    why: str


class Overview(BaseModel):
    purpose: str
    languages: list[str]
    frameworks: list[str]
    structure_summary: str
    entry_points: list[FileNote]
    important_files: list[FileNote]
    major_modules: list[FileNote]
    how_to_run: str


OVERVIEW_PROMPT = """You are CodeSage, helping a developer who is new to an unfamiliar repository.
You are given the README, a directory summary, dependency files, possible entry-point files and a
file list. Write a structured overview using ONLY this material.

Rules:
1. Never invent files, folders, frameworks or commands. Every path you give must be copied exactly
   from the material provided.
2. frameworks: only runtime libraries or frameworks visible in the dependency files, README or code
   shown. Do not list testing, linting, documentation or build tools.
3. entry_points: files where the application or library starts (at most 4). If none are clear, return an empty list.
4. important_files: the 5 to 8 files a newcomer should read first, each with a one-sentence reason.
5. major_modules: the main directories or files that make up the system (at most 6),
   each with one sentence about its responsibility.
6. how_to_run: summarise setup and run steps only if the README or config documents them;
   otherwise write exactly "Not documented in the repository."
7. Write plainly, for someone new to the project."""


def _read(path: Path, limit: int) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")[:limit]


def _find_dependency_files(root: Path) -> list[Path]:
    """Look in the repo root and one level down (e.g. backend/, frontend/)."""
    folders = [root] + [d for d in sorted(root.iterdir()) if d.is_dir() and d.name not in EXCLUDED_DIRS]
    found = []
    for folder in folders:
        for name in DEPENDENCY_FILES:
            candidate = folder / name
            if candidate.is_file():
                found.append(candidate)
    return found[:4]


def build_context(repo: dict, root: Path, scan: dict) -> tuple[str, set[str]]:
    paths = [f["path"] for f in scan["files"]]
    source_paths = sorted((p for p in paths if not _is_test_path(p)), key=lambda p: (p.count("/"), p))
    test_paths = [p for p in paths if _is_test_path(p)]
    listed = (source_paths + test_paths)[:250]

    parts = [
        f"REPOSITORY: {repo['owner']}/{repo['name']}",
        f"LANGUAGE FILE COUNTS: {scan['languages']}",
        "DIRECTORY SUMMARY (indexed files per folder):\n"
        + "\n".join(f"  {folder}: {count}" for folder, count in scan["directories"].items()),
        f"README (first 6000 characters):\n{scan['readme'][:6000] or '(no README found)'}",
    ]

    dep_blocks = []
    for path in _find_dependency_files(root):
        dep_blocks.append(f"--- {path.relative_to(root).as_posix()} ---\n{_read(path, 2500)}")
    parts.append("DEPENDENCY / CONFIG FILES:\n" + ("\n\n".join(dep_blocks) or "(none found)"))

    entry_paths = sorted(
        (p for p in paths if p.rsplit("/", 1)[-1] in ENTRY_POINT_NAMES and p.count("/") <= 3),
        key=lambda p: (p.count("/"), p),
    )[:6]
    entry_blocks = []
    for p in entry_paths[:3]:
        first_lines = "\n".join(_read(root / p, 3000).splitlines()[:30])
        entry_blocks.append(f"--- {p} (first 30 lines) ---\n{first_lines}")
    parts.append(
        "POSSIBLE ENTRY POINT FILES: " + (", ".join(entry_paths) or "(none found)")
        + "\n\n" + "\n\n".join(entry_blocks)
    )

    parts.append("FILE LIST (indexed files):\n" + "\n".join(listed))
    return "\n\n".join(parts), set(paths)


def _path_is_real(path: str, root: Path) -> bool:
    """A path from the model is kept only if it points to something inside the repo."""
    cleaned = path.strip().replace("\\", "/").strip("/")
    if not cleaned or ".." in cleaned.split("/"):
        return False
    target = (root / cleaned).resolve()
    return target.is_relative_to(root.resolve()) and target.exists()


def generate_overview(repo_id: str) -> dict:
    repo = get_repository(repo_id)
    root = WORKSPACE_DIR / f"{repo['owner']}__{repo['name']}"
    if not root.exists():
        raise FileNotFoundError("The repository files are missing on the server. Add the repository again.")

    scan = scan_repository(str(root))
    context, _ = build_context(repo, root, scan)

    config = types.GenerateContentConfig(
        system_instruction=OVERVIEW_PROMPT,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=Overview,
    )
    overview = Overview.model_validate_json(call_gemini(context, config)).model_dump()

    # Deterministic check: drop any file path that does not really exist
    dropped = 0
    for key in ("entry_points", "important_files", "major_modules"):
        real = [item for item in overview[key] if _path_is_real(item["path"], root)]
        dropped += len(overview[key]) - len(real)
        overview[key] = real
    overview["dropped_paths"] = dropped

    update_repository(repo_id, overview=overview)
    return overview