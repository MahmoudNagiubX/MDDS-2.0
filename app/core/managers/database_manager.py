from pathlib import Path
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterable, Optional
from collections.abc import Iterator


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class DatabaseManager:
    """Small SQLite helper that keeps database paths independent of the CWD."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else PROJECT_ROOT / "instance" / "app.db"

    def get_connection(self) -> sqlite3.Connection:
        path = Path(self.db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        connection = self.get_connection()
        try:
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def execute(self, query: str, params: Iterable[Any] = ()) -> None:
        with self.connection() as connection:
            connection.execute(query, tuple(params))

    def execute_and_get_id(
        self, query: str, params: Iterable[Any] = ()
    ) -> Optional[int]:
        with self.connection() as connection:
            cursor = connection.execute(query, tuple(params))
            row_id = cursor.lastrowid
            return row_id if row_id else None

    def fetch_one(
        self, query: str, params: Iterable[Any] = ()
    ) -> Optional[sqlite3.Row]:
        with self.connection() as connection:
            return connection.execute(query, tuple(params)).fetchone()

    def fetch_all(
        self, query: str, params: Iterable[Any] = ()
    ) -> list[sqlite3.Row]:
        with self.connection() as connection:
            return connection.execute(query, tuple(params)).fetchall()

    def init_db(self) -> None:
        """Create missing tables without altering existing rows or schemas."""
        with self.connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS prediction_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    model_type TEXT NOT NULL,
                    input_summary TEXT,
                    prediction_result TEXT NOT NULL,
                    probability REAL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );
                CREATE TABLE IF NOT EXISTS chat_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );
                """
            )


db_manager = DatabaseManager()
