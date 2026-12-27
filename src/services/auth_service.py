"""Local prototype authentication; no passwords or raw tokens are persisted.

Use a separate SQLite file for authentication; inject existing SessionService.
Only expose the token-bound methods to the learner interface.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import hmac
from pathlib import Path
import re
import secrets
import sqlite3
import time


MIN_PASSWORD_LENGTH = 8
PBKDF2_ITERATIONS = 600_000
SESSION_TTL_SECONDS = 8 * 60 * 60
USERNAME_PATTERN = re.compile(r"[a-zA-Z0-9_]{3,32}\Z")


class AuthenticationError(ValueError):
    """Invalid credentials, expired session or insufficient access."""


class RegistrationError(ValueError):
    """Invalid registration details or duplicate username."""


@dataclass(frozen=True)
class Account:
    username: str
    student_id: str
    display_name: str
    onboarding_completed: bool


def _password_digest(password: str, salt: bytes, iterations: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


def _token_digest(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


class AuthService:
    def __init__(self, db_path: str | Path, session_service, *, ttl_seconds: int = SESSION_TTL_SECONDS):
        if ttl_seconds <= 0:
            raise ValueError("Session lifetime must be positive.")
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._sessions = session_service
        self._ttl_seconds = ttl_seconds
        with self._connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS auth_accounts (
                    username TEXT PRIMARY KEY,
                    student_id TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL,
                    password_hash BLOB NOT NULL,
                    salt BLOB NOT NULL,
                    iterations INTEGER NOT NULL,
                    onboarding_completed INTEGER NOT NULL DEFAULT 0
                        CHECK (onboarding_completed IN (0, 1))
                );
                CREATE TABLE IF NOT EXISTS auth_tokens (
                    token_hash BLOB PRIMARY KEY,
                    username TEXT NOT NULL REFERENCES auth_accounts(username) ON DELETE CASCADE,
                    expires_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS auth_tokens_expiration ON auth_tokens(expires_at);
            """)

    @contextmanager
    def _connection(self):
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _account(row) -> Account:
        return Account(row["username"], row["student_id"], row["display_name"], bool(row["onboarding_completed"]))

    def register(self, username: str, display_name: str, password: str) -> Account:
        username = username.strip()
        display_name = display_name.strip()
        if not USERNAME_PATTERN.fullmatch(username):
            raise RegistrationError("Username must contain 3–32 letters, digits or underscores.")
        username = username.lower()
        if not 1 <= len(display_name) <= 80:
            raise RegistrationError("Display name must contain 1–80 characters.")
        if not MIN_PASSWORD_LENGTH <= len(password) <= 128:
            raise RegistrationError(f"Password must contain {MIN_PASSWORD_LENGTH}–128 characters.")
        with self._connection() as db:
            if db.execute("SELECT 1 FROM auth_accounts WHERE username = ?", (username,)).fetchone():
                raise RegistrationError("This username is already taken.")
        salt = secrets.token_bytes(16)
        digest = _password_digest(password, salt, PBKDF2_ITERATIONS)
        state = self._sessions.create_session(display_name)
        student_id = str(state["profile"].student_id)
        # Two databases are used: if registration fails, remove the newly created learner.
        try:
            with self._connection() as db:
                db.execute("""INSERT INTO auth_accounts
                    (username, student_id, display_name, password_hash, salt, iterations)
                    VALUES (?, ?, ?, ?, ?, ?)""",
                    (username, student_id, display_name, digest, salt, PBKDF2_ITERATIONS))
        except sqlite3.IntegrityError as exc:
            self._sessions.delete_session(student_id)
            raise RegistrationError("This username is already taken.") from exc
        except Exception:
            self._sessions.delete_session(student_id)
            raise
        return Account(username, student_id, display_name, False)

    def login(self, username: str, password: str) -> str:
        username = username.strip().lower()
        if len(password) > 128 or len(username) > 32:
            raise AuthenticationError("Invalid username or password.")
        with self._connection() as db:
            row = db.execute("SELECT * FROM auth_accounts WHERE username = ?", (username,)).fetchone()
        # Do comparable hashing work even when the account does not exist.
        salt = bytes(row["salt"]) if row else bytes(16)
        iterations = row["iterations"] if row else PBKDF2_ITERATIONS
        expected = bytes(row["password_hash"]) if row else bytes(32)
        actual = _password_digest(password, salt, iterations)
        valid = hmac.compare_digest(actual, expected)
        if row is None or not valid:
            raise AuthenticationError("Invalid username or password.")
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._connection() as db:
            db.execute("DELETE FROM auth_tokens WHERE expires_at <= ?", (now,))
            db.execute("INSERT INTO auth_tokens VALUES (?, ?, ?)",
                       (_token_digest(token), username, now + self._ttl_seconds))
        return token

    def get_account(self, token: str) -> Account:
        if not isinstance(token, str) or not token or len(token) > 128:
            raise AuthenticationError("Please log in again.")
        with self._connection() as db:
            row = db.execute("""SELECT a.* FROM auth_accounts a
                JOIN auth_tokens t ON a.username = t.username
                WHERE t.token_hash = ? AND t.expires_at > ?""",
                (_token_digest(token), time.time())).fetchone()
        if row is None:
            raise AuthenticationError("Please log in again.")
        return self._account(row)

    def logout(self, token: str) -> None:
        if not isinstance(token, str) or not token or len(token) > 128:
            return
        with self._connection() as db:
            db.execute("DELETE FROM auth_tokens WHERE token_hash = ?", (_token_digest(token),))

    def complete_onboarding(self, token: str) -> Account:
        account = self.get_account(token)
        with self._connection() as db:
            db.execute("UPDATE auth_accounts SET onboarding_completed = 1 WHERE username = ?", (account.username,))
        return self.get_account(token)

    def get_session(self, token: str):
        return self._sessions.get_session(self.get_account(token).student_id)

    def _learning_account(self, token: str) -> Account:
        account = self.get_account(token)
        if not account.onboarding_completed:
            raise AuthenticationError("Complete onboarding before starting the diagnostic.")
        return account

    def complete_diagnostic(self, token: str, answers: dict[str, str]):
        return self._sessions.complete_diagnostic(self._learning_account(token).student_id, answers)

    def prepare_activity(self, token: str):
        return self._sessions.prepare_activity(self._learning_account(token).student_id)

    def submit_answer(self, token: str, exercise_id: str, answer: str):
        return self._sessions.submit_answer(self._learning_account(token).student_id, exercise_id, answer)


    def replace_open_exercise(self, token: str, exercise_id: str):
        return self._sessions.replace_open_exercise(self._learning_account(token).student_id, exercise_id)
