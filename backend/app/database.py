import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

# The database file lives at backend/codesage.db
DB_PATH = Path(__file__).resolve().parents[1] / "codesage.db"

# Columns that update_repository() is allowed to change
UPDATABLE = {
    "status", "status_detail", "file_count", "chunk_count",
    "languages", "readme", "error", "overview",
}


def _run(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    """Open a connection, run one SQL statement, save changes, close."""
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(sql, params)
        conn.commit()
        return cursor.fetchall()
    finally:
        conn.close()


def init_db() -> None:
    _run("""
        CREATE TABLE IF NOT EXISTS repositories (
            id            TEXT PRIMARY KEY,
            owner         TEXT NOT NULL,
            name          TEXT NOT NULL,
            url           TEXT NOT NULL,
            status        TEXT NOT NULL,
            status_detail TEXT DEFAULT '',
            file_count    INTEGER DEFAULT 0,
            chunk_count   INTEGER DEFAULT 0,
            languages     TEXT DEFAULT '{}',
            readme        TEXT DEFAULT '',
            error         TEXT DEFAULT '',
            created_at    TEXT NOT NULL
        )
    """)
    # Simple migration: add the overview column if the table was created before it existed
    try:
        _run("ALTER TABLE repositories ADD COLUMN overview TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass  # column already exists
    _run("""
        CREATE TABLE IF NOT EXISTS onboarding (
            repo_id       TEXT PRIMARY KEY,
            level         TEXT NOT NULL,
            familiar_with TEXT DEFAULT '',
            roadmap       TEXT NOT NULL,
            completed     TEXT DEFAULT '[]',
            created_at    TEXT NOT NULL
        )
    """)
    _run("""
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            email         TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at    TEXT NOT NULL
        )
    """)
    _run("""
        CREATE TABLE IF NOT EXISTS user_repositories (
            user_id  INTEGER NOT NULL,
            repo_id  TEXT NOT NULL,
            added_at TEXT NOT NULL,
            PRIMARY KEY (user_id, repo_id)
        )
    """)
    _run("""
        CREATE TABLE IF NOT EXISTS user_onboarding (
            user_id       INTEGER NOT NULL,
            repo_id       TEXT NOT NULL,
            level         TEXT NOT NULL,
            familiar_with TEXT DEFAULT '',
            roadmap       TEXT NOT NULL,
            completed     TEXT DEFAULT '[]',
            created_at    TEXT NOT NULL,
            PRIMARY KEY (user_id, repo_id)
        )
    """)
    # Jobs that were running when the server stopped are dead; mark them failed.
    _run("""
        UPDATE repositories
        SET status = 'failed', status_detail = 'Indexing failed',
            error = 'Indexing was interrupted by a server restart'
        WHERE status NOT IN ('ready', 'failed')
    """)


def _to_dict(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["languages"] = json.loads(data["languages"] or "{}")
    data["overview"] = json.loads(data["overview"]) if data.get("overview") else None
    return data


def upsert_repository(repo_id: str, owner: str, name: str, url: str) -> None:
    """Create the repository row, or reset it if it already exists."""
    _run(
        """
        INSERT INTO repositories (id, owner, name, url, status, status_detail, created_at)
        VALUES (?, ?, ?, ?, 'queued', 'Waiting to start...', ?)
        ON CONFLICT(id) DO UPDATE SET
            status = 'queued', status_detail = 'Waiting to start...', error = '',
            file_count = 0, chunk_count = 0, languages = '{}', readme = '', overview = ''
        """,
        (repo_id, owner, name, url, datetime.now(timezone.utc).isoformat()),
    )


def update_repository(repo_id: str, **fields) -> None:
    unknown = set(fields) - UPDATABLE
    if unknown:
        raise ValueError(f"Cannot update columns: {unknown}")
    if "languages" in fields:
        fields["languages"] = json.dumps(fields["languages"])
    if "overview" in fields:
        fields["overview"] = json.dumps(fields["overview"])
    assignments = ", ".join(f"{column} = ?" for column in fields)
    _run(f"UPDATE repositories SET {assignments} WHERE id = ?", (*fields.values(), repo_id))


def get_repository(repo_id: str) -> dict | None:
    rows = _run("SELECT * FROM repositories WHERE id = ?", (repo_id,))
    return _to_dict(rows[0]) if rows else None


def list_repositories() -> list[dict]:
    rows = _run("SELECT * FROM repositories ORDER BY created_at DESC")
    return [_to_dict(r) for r in rows]






def get_user_by_email(email: str) -> dict | None:
    rows = _run("SELECT * FROM users WHERE email = ?", (email,))
    return dict(rows[0]) if rows else None


def get_user_by_id(user_id: int) -> dict | None:
    rows = _run("SELECT * FROM users WHERE id = ?", (user_id,))
    return dict(rows[0]) if rows else None


def create_user(email: str, password_hash: str) -> None:
    _run(
        "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
        (email, password_hash, datetime.now(timezone.utc).isoformat()),
    )



# ---------- Which user owns which repository ----------

def link_repository(user_id: int, repo_id: str) -> None:
    _run(
        "INSERT OR IGNORE INTO user_repositories (user_id, repo_id, added_at) VALUES (?, ?, ?)",
        (user_id, repo_id, datetime.now(timezone.utc).isoformat()),
    )


def user_has_repository(user_id: int, repo_id: str) -> bool:
    rows = _run(
        "SELECT 1 FROM user_repositories WHERE user_id = ? AND repo_id = ?", (user_id, repo_id)
    )
    return bool(rows)


def list_user_repositories(user_id: int) -> list[dict]:
    rows = _run(
        """
        SELECT r.* FROM repositories r
        JOIN user_repositories ur ON ur.repo_id = r.id
        WHERE ur.user_id = ?
        ORDER BY ur.added_at DESC
        """,
        (user_id,),
    )
    return [_to_dict(r) for r in rows]


# ---------- Onboarding roadmap and progress, one per user and repository ----------

def save_onboarding(user_id: int, repo_id: str, level: str, familiar_with: str, roadmap: dict) -> None:
    """Save a new roadmap (replacing this user's old one) and reset their progress."""
    _run(
        """
        INSERT INTO user_onboarding (user_id, repo_id, level, familiar_with, roadmap, completed, created_at)
        VALUES (?, ?, ?, ?, ?, '[]', ?)
        ON CONFLICT(user_id, repo_id) DO UPDATE SET
            level = excluded.level, familiar_with = excluded.familiar_with,
            roadmap = excluded.roadmap, completed = '[]', created_at = excluded.created_at
        """,
        (user_id, repo_id, level, familiar_with, json.dumps(roadmap),
         datetime.now(timezone.utc).isoformat()),
    )


def get_onboarding(user_id: int, repo_id: str) -> dict | None:
    rows = _run(
        "SELECT * FROM user_onboarding WHERE user_id = ? AND repo_id = ?", (user_id, repo_id)
    )
    if not rows:
        return None
    data = dict(rows[0])
    data["roadmap"] = json.loads(data["roadmap"])
    data["completed"] = json.loads(data["completed"])
    return data


def set_step_completed(user_id: int, repo_id: str, step_id: int, completed: bool) -> None:
    record = get_onboarding(user_id, repo_id)
    done = set(record["completed"])
    if completed:
        done.add(step_id)
    else:
        done.discard(step_id)
    _run(
        "UPDATE user_onboarding SET completed = ? WHERE user_id = ? AND repo_id = ?",
        (json.dumps(sorted(done)), user_id, repo_id),
    )