import re
import shutil
import stat
import os
from pathlib import Path

from git import Repo
from git.exc import GitCommandError

# Where downloaded repos are stored: backend/workspace/
WORKSPACE_DIR = Path(__file__).resolve().parents[2] / "workspace"

# Matches https://github.com/<owner>/<repo> (optionally ending in .git or /)
GITHUB_URL_PATTERN = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)


def parse_github_url(url: str) -> tuple[str, str]:
    """Validate a GitHub URL and return (owner, repo)."""
    match = GITHUB_URL_PATTERN.match(url.strip())
    if not match:
        raise ValueError(
            "Invalid GitHub URL. Use the format https://github.com/owner/repo"
        )
    return match.group(1), match.group(2)


def _remove_readonly(func, path, _exc):
    """Windows marks files inside .git as read-only; this unlocks them so they can be deleted."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def clone_repository(url: str) -> dict:
    """Shallow-clone a public repo into the workspace and return its details."""
    owner, repo = parse_github_url(url)

    WORKSPACE_DIR.mkdir(exist_ok=True)
    target = WORKSPACE_DIR / f"{owner}__{repo}"

    # If we downloaded this repo before, delete the old copy first
    if target.exists():
        shutil.rmtree(target, onexc=_remove_readonly)

    try:
        Repo.clone_from(
            f"https://github.com/{owner}/{repo}.git",
            target,
            depth=1,  # shallow clone: latest snapshot only, no history
            env={"GIT_TERMINAL_PROMPT": "0"},  # fail instead of asking for a password
        )
    except GitCommandError:
        raise ValueError(
            "Could not download this repository. It may be private or may not exist."
        )

    return {"owner": owner, "repo": repo, "local_path": str(target)}