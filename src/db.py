"""Persistent SQLite database and strict user-ownership access control for Edusarthi AI."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parents[1] / "edusarthi.db"

_PBKDF2_ITERATIONS = 200_000


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """Create tables and indexes if they do not exist."""
    with _get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                updated_at REAL NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_conversations_user_updated
                ON conversations(user_id, updated_at DESC);

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                position INTEGER NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_messages_conv_pos
                ON messages(conversation_id, user_id, position ASC);

            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL UNIQUE,
                user_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                extracted_text TEXT NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_documents_user_conv
                ON documents(user_id, conversation_id);
            """
        )


# -----------------------------------------------------------------------------
# Password Hashing & User Authentication
# -----------------------------------------------------------------------------
def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        _PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iter_str, salt, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def register_user(name: str, email: str, password: str) -> tuple[dict[str, str] | None, str | None]:
    """Register a new user with a securely hashed password."""
    clean_name = name.strip()
    clean_email = email.strip().lower()
    if not clean_name:
        return None, "Please enter your full name."
    if not clean_email or "@" not in clean_email:
        return None, "Please enter a valid email address."
    if len(password) < 6:
        return None, "Password must be at least 6 characters long."

    user_id = str(uuid.uuid4())
    pw_hash = _hash_password(password)
    now = time.time()

    try:
        with _get_connection() as conn:
            conn.execute(
                "INSERT INTO users (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, clean_name, clean_email, pw_hash, now),
            )
    except sqlite3.IntegrityError:
        return None, "An account with this email already exists. Please log in."

    return {"id": user_id, "name": clean_name, "email": clean_email}, None


def authenticate_user(email: str, password: str) -> tuple[dict[str, str] | None, str | None]:
    """Verify email + password and return user dict if valid."""
    clean_email = email.strip().lower()
    if not clean_email or not password:
        return None, "Please enter both email and password."

    with _get_connection() as conn:
        row = conn.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()

    if not row or not _verify_password(password, row["password_hash"]):
        return None, "Invalid email or password."

    return {"id": row["id"], "name": row["name"], "email": row["email"]}, None


# -----------------------------------------------------------------------------
# Ownership-Enforced Conversation, Message & Document Operations
# -----------------------------------------------------------------------------
def _assert_conversation_owner(conn: sqlite3.Connection, conversation_id: str, user_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM conversations WHERE id = ? AND user_id = ?",
        (conversation_id, user_id),
    ).fetchone()
    return row is not None


def list_user_conversations(user_id: str) -> dict[str, dict[str, Any]]:
    """Return all conversations (with messages and document info) owned by user_id."""
    with _get_connection() as conn:
        conv_rows = conn.execute(
            "SELECT id, title, updated_at FROM conversations WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()

        sessions: dict[str, dict[str, Any]] = {}
        for c in conv_rows:
            cid = c["id"]
            msg_rows = conn.execute(
                "SELECT role, content FROM messages WHERE conversation_id = ? AND user_id = ? ORDER BY position ASC, id ASC",
                (cid, user_id),
            ).fetchall()
            doc_row = conn.execute(
                "SELECT filename, extracted_text FROM documents WHERE conversation_id = ? AND user_id = ?",
                (cid, user_id),
            ).fetchone()
            sessions[cid] = {
                "title": c["title"],
                "messages": [{"role": m["role"], "content": m["content"]} for m in msg_rows],
                "pdf_name": doc_row["filename"] if doc_row else "",
                "pdf_text": doc_row["extracted_text"] if doc_row else "",
                "updated_at": c["updated_at"],
            }
        return sessions


def get_conversation(conversation_id: str, user_id: str) -> dict[str, Any] | None:
    """Fetch a single conversation only if owned by user_id."""
    with _get_connection() as conn:
        c = conn.execute(
            "SELECT id, title, updated_at FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if not c:
            return None
        msg_rows = conn.execute(
            "SELECT role, content FROM messages WHERE conversation_id = ? AND user_id = ? ORDER BY position ASC, id ASC",
            (conversation_id, user_id),
        ).fetchall()
        doc_row = conn.execute(
            "SELECT filename, extracted_text FROM documents WHERE conversation_id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        return {
            "id": c["id"],
            "title": c["title"],
            "messages": [{"role": m["role"], "content": m["content"]} for m in msg_rows],
            "pdf_name": doc_row["filename"] if doc_row else "",
            "pdf_text": doc_row["extracted_text"] if doc_row else "",
            "updated_at": c["updated_at"],
        }


def create_conversation(user_id: str, title: str = "New Conversation") -> str:
    """Create a new conversation owned by user_id and return its ID."""
    cid = str(uuid.uuid4())[:12]
    now = time.time()
    with _get_connection() as conn:
        conn.execute(
            "INSERT INTO conversations (id, user_id, title, updated_at, created_at) VALUES (?, ?, ?, ?, ?)",
            (cid, user_id, title, now, now),
        )
    return cid


def update_conversation_title(conversation_id: str, user_id: str, title: str) -> bool:
    """Update conversation title only if owned by user_id."""
    now = time.time()
    with _get_connection() as conn:
        cur = conn.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (title, now, conversation_id, user_id),
        )
        return cur.rowcount > 0


def delete_conversation(conversation_id: str, user_id: str) -> bool:
    """Delete conversation (and cascaded messages/documents) only if owned by user_id."""
    with _get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        return cur.rowcount > 0


def add_message(conversation_id: str, user_id: str, role: str, content: str) -> bool:
    """Append a message to a conversation only if owned by user_id."""
    now = time.time()
    with _get_connection() as conn:
        if not _assert_conversation_owner(conn, conversation_id, user_id):
            return False
        row = conn.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 AS next_pos FROM messages WHERE conversation_id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        next_pos = int(row["next_pos"]) if row else 0
        conn.execute(
            "INSERT INTO messages (conversation_id, user_id, role, content, position, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (conversation_id, user_id, role, content, next_pos, now),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ? AND user_id = ?",
            (now, conversation_id, user_id),
        )
        return True


def delete_message_at(conversation_id: str, user_id: str, index: int) -> bool:
    """Delete a message at list index only if conversation is owned by user_id."""
    now = time.time()
    with _get_connection() as conn:
        if not _assert_conversation_owner(conn, conversation_id, user_id):
            return False
        rows = conn.execute(
            "SELECT id FROM messages WHERE conversation_id = ? AND user_id = ? ORDER BY position ASC, id ASC",
            (conversation_id, user_id),
        ).fetchall()
        if index < 0 or index >= len(rows):
            return False
        msg_id = rows[index]["id"]
        conn.execute("DELETE FROM messages WHERE id = ? AND user_id = ?", (msg_id, user_id))
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ? AND user_id = ?",
            (now, conversation_id, user_id),
        )
        return True


def upsert_conversation_document(
    conversation_id: str,
    user_id: str,
    filename: str,
    extracted_text: str,
) -> str | None:
    """Store or replace the uploaded document for a conversation owned by user_id."""
    now = time.time()
    doc_id = str(uuid.uuid4())[:12]
    with _get_connection() as conn:
        if not _assert_conversation_owner(conn, conversation_id, user_id):
            return None
        existing = conn.execute(
            "SELECT id FROM documents WHERE conversation_id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if existing:
            doc_id = existing["id"]
            conn.execute(
                "UPDATE documents SET filename = ?, extracted_text = ?, created_at = ? WHERE id = ? AND user_id = ?",
                (filename, extracted_text, now, doc_id, user_id),
            )
        else:
            conn.execute(
                "INSERT INTO documents (id, conversation_id, user_id, filename, extracted_text, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (doc_id, conversation_id, user_id, filename, extracted_text, now),
            )
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ? AND user_id = ?",
            (now, conversation_id, user_id),
        )
        return doc_id


def get_conversation_document(conversation_id: str, user_id: str) -> dict[str, str] | None:
    """Return document metadata & text only if owned by user_id."""
    with _get_connection() as conn:
        row = conn.execute(
            "SELECT id, filename, extracted_text FROM documents WHERE conversation_id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "filename": row["filename"],
            "extracted_text": row["extracted_text"],
        }
