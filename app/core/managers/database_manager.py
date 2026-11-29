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
                BEGIN IMMEDIATE;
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
                CREATE TABLE IF NOT EXISTS patient_profiles (
                    user_id INTEGER PRIMARY KEY,
                    date_of_birth TEXT,
                    sex TEXT,
                    height_cm REAL,
                    weight_kg REAL,
                    medical_conditions_json TEXT NOT NULL DEFAULT '[]',
                    known_allergies_json TEXT NOT NULL DEFAULT '[]',
                    current_medications_json TEXT NOT NULL DEFAULT '[]',
                    family_history_json TEXT NOT NULL DEFAULT '[]',
                    smoking_status TEXT,
                    physical_activity TEXT,
                    assistant_context_consent INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS assessments (
                    assessment_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    module TEXT NOT NULL CHECK (module IN ('cardiovascular', 'diabetes', 'kidney', 'brain')),
                    created_at TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    model_metadata_json TEXT NOT NULL DEFAULT '{}',
                    input_snapshot_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    explanation_json TEXT NOT NULL,
                    limitations_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'complete' CHECK (status IN ('complete', 'partial')),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_assessments_user_created
                    ON assessments(user_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_assessments_user_module_created
                    ON assessments(user_id, module, created_at DESC);
                CREATE TABLE IF NOT EXISTS assessment_assets (
                    assessment_id TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    asset_type TEXT NOT NULL CHECK (asset_type IN ('original', 'gradcam', 'gradcam_overlay', 'mask', 'segmentation_overlay')),
                    relative_path TEXT NOT NULL UNIQUE,
                    mime_type TEXT NOT NULL,
                    width INTEGER NOT NULL,
                    height INTEGER NOT NULL,
                    PRIMARY KEY (assessment_id, asset_type),
                    FOREIGN KEY (assessment_id) REFERENCES assessments(assessment_id) ON DELETE CASCADE,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                """
            )
            assessment_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(assessments)").fetchall()
            }
            if "model_metadata_json" not in assessment_columns:
                connection.execute(
                    "ALTER TABLE assessments ADD COLUMN model_metadata_json TEXT NOT NULL DEFAULT '{}'"
                )


db_manager = DatabaseManager()
