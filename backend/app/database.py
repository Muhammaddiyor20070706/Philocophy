"""SQLite persistence and context window management for philosophy conversations."""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Iterator
import uuid


def _utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _derive_title(first_message: str, max_length: int = 48) -> str:
    """Create a clean conversation title from the user's opening prompt."""
    normalized = " ".join(first_message.split())
    if len(normalized) <= max_length:
        return normalized
    return normalized[: max_length - 1].rstrip() + "…"


@contextmanager
def get_connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open a configured SQLite connection and commit/rollback cleanly."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path) -> None:
    """Initialize the SQLite schema for conversations and messages."""
    with get_connection(db_path) as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_messages_conversation_id
                ON messages (conversation_id, id);
            """
        )


def conversation_exists(db_path: Path, conversation_id: str) -> bool:
    """Return True if a conversation record exists."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        return row is not None


def get_recent_context_messages(
    db_path: Path,
    conversation_id: str,
    max_turns: int = 10,
) -> list[dict[str, str]]:
    """Retrieve the last `max_turns` turns (up to `max_turns * 2` messages) chronologically.

    One turn corresponds to one user prompt and one assistant reply. Limiting context to
    the most recent turns prevents exceeding the local model's context window while keeping
    immediate philosophical thread continuity.
    """
    if max_turns <= 0:
        return []

    message_limit = max_turns * 2
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT role, content
            FROM (
                SELECT id, role, content
                FROM messages
                WHERE conversation_id = ?
                ORDER BY id DESC
                LIMIT ?
            ) recent
            ORDER BY id ASC
            """,
            (conversation_id, message_limit),
        ).fetchall()

    return [{"role": row["role"], "content": row["content"]} for row in rows]


def save_turn(
    db_path: Path,
    conversation_id: str | None,
    user_message: str,
    assistant_message: str,
) -> tuple[str, str]:
    """Persist a completed user + assistant turn to SQLite in a single transaction.

    Returns `(conversation_id, title)`.
    """
    now = _utc_now_iso()
    conv_id = conversation_id or str(uuid.uuid4())

    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id, title FROM conversations WHERE id = ?",
            (conv_id,),
        ).fetchone()

        if existing is None:
            title = _derive_title(user_message)
            conn.execute(
                """
                INSERT INTO conversations (id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (conv_id, title, now, now),
            )
        else:
            title = existing["title"]
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conv_id),
            )

        conn.execute(
            """
            INSERT INTO messages (conversation_id, role, content, created_at)
            VALUES (?, 'user', ?, ?)
            """,
            (conv_id, user_message, now),
        )
        conn.execute(
            """
            INSERT INTO messages (conversation_id, role, content, created_at)
            VALUES (?, 'assistant', ?, ?)
            """,
            (conv_id, assistant_message, _utc_now_iso()),
        )

    return conv_id, title


def list_conversations(db_path: Path) -> list[dict]:
    """List all saved conversations ordered from most recently updated to oldest."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                c.id,
                c.title,
                c.created_at,
                c.updated_at,
                COUNT(m.id) AS message_count
            FROM conversations c
            LEFT JOIN messages m ON m.conversation_id = c.id
            GROUP BY c.id
            ORDER BY c.updated_at DESC
            """
        ).fetchall()

    return [dict(row) for row in rows]


def get_conversation(db_path: Path, conversation_id: str) -> dict | None:
    """Return full conversation metadata and all persisted messages, or None if missing."""
    with get_connection(db_path) as conn:
        conv = conn.execute(
            "SELECT id, title, created_at, updated_at FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        if conv is None:
            return None

        msg_rows = conn.execute(
            """
            SELECT id, role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id ASC
            """,
            (conversation_id,),
        ).fetchall()

    return {
        "id": conv["id"],
        "title": conv["title"],
        "created_at": conv["created_at"],
        "updated_at": conv["updated_at"],
        "messages": [dict(row) for row in msg_rows],
    }


def delete_conversation(db_path: Path, conversation_id: str) -> bool:
    """Delete a conversation and its messages. Returns True if a record was removed."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM conversations WHERE id = ?",
            (conversation_id,),
        )
        return cursor.rowcount > 0
