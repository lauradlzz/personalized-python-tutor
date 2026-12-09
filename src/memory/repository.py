import sqlite3

from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone

from pydantic import TypeAdapter

from config.settings import MEMORY_DB_PATH
from src.agent.state import AgentState


STATE_ADAPTER = TypeAdapter(AgentState)


class SessionRepository:
    """Manage persistent learning sessions using SQLite."""

    def __init__(
        self,
        db_path: str | Path = MEMORY_DB_PATH
    ):

        self.db_path = Path(db_path)

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.initialize_database()

    def connect(self) -> sqlite3.Connection:
        """Open a database connection."""

        connection = sqlite3.connect(
            self.db_path,
            timeout=10
        )

        connection.row_factory = sqlite3.Row

        return connection

    def initialize_database(self) -> None:
        """Create the session table if needed."""

        with closing(self.connect()) as connection:

            with connection:

                connection.execute("""
                    CREATE TABLE IF NOT EXISTS learning_sessions (
                        student_id TEXT PRIMARY KEY,
                        student_name TEXT NOT NULL,
                        status TEXT NOT NULL,
                        state_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                """)

    def save_session(
        self,
        state: AgentState
    ) -> str:
        """Save or update a learning session."""

        validated_state = STATE_ADAPTER.validate_python(
            state
        )

        profile = validated_state["profile"]

        status = validated_state["status"]

        student_id = str(profile.student_id)

        state_json = STATE_ADAPTER.dump_json(
            validated_state
        ).decode("utf-8")

        now = datetime.now(
            timezone.utc
        ).isoformat()

        with closing(self.connect()) as connection:

            with connection:

                connection.execute("""
                    INSERT INTO learning_sessions (
                        student_id,
                        student_name,
                        status,
                        state_json,
                        created_at,
                        updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)

                    ON CONFLICT(student_id)
                    DO UPDATE SET
                        student_name = excluded.student_name,
                        status = excluded.status,
                        state_json = excluded.state_json,
                        updated_at = excluded.updated_at
                """, (
                    student_id,
                    profile.name,
                    status,
                    state_json,
                    now,
                    now
                ))

        return student_id

    def load_session(
        self,
        student_id: str
    ) -> AgentState | None:
        """Restore a previously saved session."""

        with closing(self.connect()) as connection:

            row = connection.execute("""
                SELECT state_json
                FROM learning_sessions
                WHERE student_id = ?
            """, (
                str(student_id),
            )).fetchone()

        if row is None:
            return None

        return STATE_ADAPTER.validate_json(
            row["state_json"]
        )

    def list_sessions(self) -> list[dict]:
        """List saved learning sessions."""

        with closing(self.connect()) as connection:

            rows = connection.execute("""
                SELECT
                    student_id,
                    student_name,
                    status,
                    created_at,
                    updated_at
                FROM learning_sessions
                ORDER BY updated_at DESC
            """).fetchall()

        return [dict(row) for row in rows]

    def delete_session(
        self,
        student_id: str
    ) -> bool:
        """Delete a learning session."""

        with closing(self.connect()) as connection:

            with connection:

                cursor = connection.execute("""
                    DELETE FROM learning_sessions
                    WHERE student_id = ?
                """, (
                    str(student_id),
                ))

                deleted = cursor.rowcount > 0

        return deleted