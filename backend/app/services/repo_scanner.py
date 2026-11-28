import os
from collections import Counter
from pathlib import Path

# Only these file types enter the pipeline, mapped to a language label
EXTENSION_LANGUAGES = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".md": "markdown",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".html": "html",
    ".css": "css",
}

# Folders we never enter
EXCLUDED_DIRS = {
    "node_modules", ".git", "venv", ".venv", "env", "__pycache__",
    "dist", "build", ".next", "coverage", ".idea", ".vscode",
}

# Huge auto-generated files that add no understanding
EXCLUDED_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml"}

MAX_FILE_SIZE = 200 * 1024  # skip files bigger than 200 KB
MAX_FILES = 2000            # safety limit for very large repositories


def _is_binary(path: Path) -> bool:
    """A file containing a null byte in its first 1 KB is almost certainly not text."""
    with open(path, "rb") as f:
        return b"\x00" in f.read(1024)


def scan_repository(local_path: str) -> dict:
    root = Path(local_path)
    files = []
    skipped = {"unsupported_type": 0, "too_large": 0, "minified_or_binary": 0}
    truncated = False

    for current_dir, dirnames, filenames in os.walk(root):
        # Editing dirnames in place stops os.walk from entering excluded folders
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS]

        for name in filenames:
            path = Path(current_dir) / name
            extension = path.suffix.lower()

            if extension not in EXTENSION_LANGUAGES or name in EXCLUDED_FILES:
                skipped["unsupported_type"] += 1
                continue
            if name.endswith((".min.js", ".min.css")) or _is_binary(path):
                skipped["minified_or_binary"] += 1
                continue
            size = path.stat().st_size
            if size > MAX_FILE_SIZE:
                skipped["too_large"] += 1
                continue
            if len(files) >= MAX_FILES:
                truncated = True
                continue

            files.append({
                # relative path with forward slashes, e.g. "backend/auth.py"
                "path": path.relative_to(root).as_posix(),
                "extension": extension,
                "language": EXTENSION_LANGUAGES[extension],
                "size": size,
            })

    return {
        "files": files,
        "skipped": skipped,
        "truncated": truncated,
        "languages": dict(Counter(f["language"] for f in files)),
        "directories": _directory_summary(files),
        "readme": _read_readme(root),
    }


def _directory_summary(files: list[dict]) -> dict:
    """Count files per directory, looking only two levels deep."""
    counts = Counter()
    for f in files:
        parts = f["path"].split("/")[:-1]  # drop the file name
        folder = "/".join(parts[:2]) if parts else "(root)"
        counts[folder] += 1
    return dict(sorted(counts.items()))


def _read_readme(root: Path) -> str:
    for item in root.iterdir():
        if item.is_file() and item.name.lower() == "readme.md":
            return item.read_text(encoding="utf-8", errors="ignore")
    return ""