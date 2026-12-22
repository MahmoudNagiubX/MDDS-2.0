"""User-scoped profile and assessment persistence for the React-facing API."""

from __future__ import annotations

import json
import math
import shutil
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Mapping
from uuid import uuid4

from flask import current_app, has_app_context

from app.core.managers.database_manager import db_manager
from app.services.patient_interpretation import patient_interpretation


PROFILE_ARRAY_FIELDS = {
    "medical_conditions": "medical_conditions_json",
    "known_allergies": "known_allergies_json",
    "current_medications": "current_medications_json",
    "family_history": "family_history_json",
}
PROFILE_FIELDS = {
    "date_of_birth", "sex", "height_cm", "weight_kg", "medical_conditions",
    "known_allergies", "current_medications", "family_history", "smoking_status",
    "physical_activity", "assistant_context_consent",
}
MODULES = {"cardiovascular", "diabetes", "kidney", "brain"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json_safe(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def _json_dump(value: Any) -> str:
    return json.dumps(_json_safe(value), ensure_ascii=False, allow_nan=False, separators=(",", ":"))


class PatientWorkspaceService:
    def __init__(self, db=None) -> None:
        self.db = db or db_manager

    def _empty_profile(self, user_id: int) -> dict[str, Any]:
        return {
            "user_id": user_id,
            "date_of_birth": None,
            "sex": None,
            "height_cm": None,
            "weight_kg": None,
            "medical_conditions": [],
            "known_allergies": [],
            "current_medications": [],
            "family_history": [],
            "smoking_status": None,
            "physical_activity": None,
            "assistant_context_consent": False,
            "updated_at": None,
        }

    @staticmethod
    def _profile_row(row) -> dict[str, Any]:
        result = {
            "user_id": int(row["user_id"]),
            "date_of_birth": row["date_of_birth"],
            "sex": row["sex"],
            "height_cm": row["height_cm"],
            "weight_kg": row["weight_kg"],
            "smoking_status": row["smoking_status"],
            "physical_activity": row["physical_activity"],
            "assistant_context_consent": bool(row["assistant_context_consent"]),
            "updated_at": row["updated_at"],
        }
        for field, column in PROFILE_ARRAY_FIELDS.items():
            try:
                result[field] = json.loads(row[column])
            except (TypeError, json.JSONDecodeError):
                result[field] = []
        return result

    def get_profile(self, user_id: int) -> dict[str, Any] | None:
        user = self.db.fetch_one("SELECT id FROM users WHERE id = ? AND is_active = 1", (user_id,))
        if user is None:
            return None
        row = self.db.fetch_one("SELECT * FROM patient_profiles WHERE user_id = ?", (user_id,))
        return self._empty_profile(user_id) if row is None else self._profile_row(row)

    @staticmethod
    def _validate_profile(data: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(data, Mapping):
            raise ValueError("A JSON object is required.")
        extra = set(data) - PROFILE_FIELDS
        if extra:
            raise ValueError(f"Unsupported profile fields: {', '.join(sorted(map(str, extra)))}.")
        result: dict[str, Any] = {}
        if "date_of_birth" in data:
            value = data["date_of_birth"]
            if value is None or value == "":
                result["date_of_birth"] = None
            else:
                try:
                    parsed = date.fromisoformat(str(value))
                except ValueError as error:
                    raise ValueError("date_of_birth must use YYYY-MM-DD.") from error
                today = date.today()
                if parsed > today or parsed.year < today.year - 120:
                    raise ValueError("date_of_birth must be within a plausible age range.")
                result["date_of_birth"] = parsed.isoformat()
        if "sex" in data:
            value = data["sex"]
            allowed = {None, "female", "male", "intersex", "prefer_not_to_say"}
            if value not in allowed:
                raise ValueError("sex must be female, male, intersex, prefer_not_to_say, or null.")
            result["sex"] = value
        for field, bounds in {"height_cm": (40, 260), "weight_kg": (10, 500)}.items():
            if field in data:
                value = data[field]
                if value is None:
                    result[field] = None
                else:
                    if isinstance(value, bool):
                        raise ValueError(f"{field} must be numeric.")
                    try:
                        numeric = float(value)
                    except (TypeError, ValueError) as error:
                        raise ValueError(f"{field} must be numeric.") from error
                    if not math.isfinite(numeric) or not bounds[0] <= numeric <= bounds[1]:
                        raise ValueError(f"{field} must be between {bounds[0]} and {bounds[1]}.")
                    result[field] = numeric
        enums = {
            "smoking_status": {None, "never", "former", "current", "unknown"},
            "physical_activity": {None, "low", "moderate", "high", "unknown"},
        }
        for field, allowed in enums.items():
            if field in data:
                if data[field] not in allowed:
                    raise ValueError(f"{field} has an unsupported value.")
                result[field] = data[field]
        for field in PROFILE_ARRAY_FIELDS:
            if field in data:
                value = data[field]
                if not isinstance(value, list) or len(value) > 20:
                    raise ValueError(f"{field} must be a list with at most 20 items.")
                cleaned = []
                for item in value:
                    if not isinstance(item, str) or not item.strip() or len(item.strip()) > 200:
                        raise ValueError(f"Each {field} item must be a non-empty string up to 200 characters.")
                    cleaned.append(item.strip())
                result[field] = cleaned
        if "assistant_context_consent" in data:
            value = data["assistant_context_consent"]
            if not isinstance(value, bool):
                raise ValueError("assistant_context_consent must be a boolean.")
            result["assistant_context_consent"] = value
        return result

    def update_profile(self, user_id: int, data: Mapping[str, Any]) -> dict[str, Any] | None:
        values = self._validate_profile(data)
        if self.db.fetch_one("SELECT id FROM users WHERE id = ? AND is_active = 1", (user_id,)) is None:
            return None
        current = self.get_profile(user_id) or self._empty_profile(user_id)
        current.update(values)
        columns = {
            "date_of_birth": current["date_of_birth"],
            "sex": current["sex"],
            "height_cm": current["height_cm"],
            "weight_kg": current["weight_kg"],
            "smoking_status": current["smoking_status"],
            "physical_activity": current["physical_activity"],
            "assistant_context_consent": int(current["assistant_context_consent"]),
            "updated_at": _now_iso(),
        }
        for field, column in PROFILE_ARRAY_FIELDS.items():
            columns[column] = _json_dump(current[field])
        names = list(columns)
        with self.db.connection() as connection:
            connection.execute(
                f"INSERT INTO patient_profiles (user_id, {', '.join(names)}) VALUES (?, {', '.join('?' for _ in names)}) "
                f"ON CONFLICT(user_id) DO UPDATE SET {', '.join(f'{name}=excluded.{name}' for name in names)}",
                (user_id, *(columns[name] for name in names)),
            )
            if not current["assistant_context_consent"]:
                connection.execute("DELETE FROM chat_logs WHERE user_id = ?", (user_id,))
        return self.get_profile(user_id)

    def clear_profile(self, user_id: int) -> bool:
        with self.db.connection() as connection:
            connection.execute("DELETE FROM patient_profiles WHERE user_id = ?", (user_id,))
            connection.execute("DELETE FROM chat_logs WHERE user_id = ?", (user_id,))
        return True

    def assistant_context(self, user_id: int) -> dict[str, Any]:
        profile = self.get_profile(user_id)
        if not profile or not profile["assistant_context_consent"]:
            return {"status": "consent_required", "context": {}}
        context: dict[str, Any] = {}
        dob = profile.get("date_of_birth")
        if dob:
            born = date.fromisoformat(dob)
            today = date.today()
            age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
            context["age_years"] = age
        for key in ("sex", "height_cm", "weight_kg", "medical_conditions", "known_allergies", "current_medications", "family_history", "smoking_status", "physical_activity"):
            value = profile.get(key)
            if value not in (None, [], ""):
                context[key] = value
        return {"status": "available" if context else "no_context", "context": context}

    def assistant_consent_enabled(self, user_id: int) -> bool:
        profile = self.get_profile(user_id)
        return bool(profile and profile["assistant_context_consent"])

    def _asset_root(self) -> Path:
        if has_app_context():
            instance_path = Path(current_app.instance_path)
        else:
            instance_path = Path(self.db.db_path).resolve().parent
        return instance_path.resolve() / "uploads" / "medical"

    @staticmethod
    def _decode_assessment(row, assets: list[Any] | None = None) -> dict[str, Any]:
        assessment = {
            "id": row["assessment_id"],
            "module": row["module"],
            "created_at": row["created_at"],
            "model": json.loads(row["model_metadata_json"]),
            "inputs": json.loads(row["input_snapshot_json"]),
            "result": json.loads(row["result_json"]),
            "explanation": json.loads(row["explanation_json"]),
            "limitations": json.loads(row["limitations_json"]),
            "status": row["status"],
            "assets": [dict(asset) for asset in (assets or [])],
        }
        assessment["patient_interpretation"] = patient_interpretation(assessment)
        return assessment

    def create_assessment(self, user_id: int, assessment: Mapping[str, Any], assets: list[Mapping[str, Any]] | None = None) -> dict[str, Any]:
        module = str(assessment.get("module", ""))
        if module not in MODULES:
            raise ValueError("Unsupported assessment module.")
        assessment_id = str(assessment.get("id") or uuid4())
        created_at = str(assessment.get("created_at") or _now_iso())
        model = assessment["model"]
        status = assessment.get("status", "complete")
        if status not in {"complete", "partial"}:
            raise ValueError("Invalid assessment completion status.")
        with self.db.connection() as connection:
            connection.execute(
                """INSERT INTO assessments (
                    assessment_id, user_id, module, created_at, model_id, model_version, model_metadata_json,
                    input_snapshot_json, result_json, explanation_json, limitations_json, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    assessment_id, user_id, module, created_at, model["id"], model["version"],
                    _json_dump(model),
                    _json_dump(assessment.get("inputs", {})), _json_dump(assessment["result"]),
                    _json_dump(assessment.get("explanation", {})), _json_dump(assessment.get("limitations", [])), status,
                ),
            )
            for asset in assets or []:
                asset_type = str(asset["asset_type"])
                relative = Path(str(asset["relative_path"]))
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("Invalid private asset reference.")
                connection.execute(
                    """INSERT INTO assessment_assets
                    (assessment_id, user_id, asset_type, relative_path, mime_type, width, height)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (assessment_id, user_id, asset_type, relative.as_posix(), asset["mime_type"], int(asset["width"]), int(asset["height"])),
                )
        return self.get_assessment(user_id, assessment_id)

    def get_assessment(self, user_id: int, assessment_id: str) -> dict[str, Any] | None:
        row = self.db.fetch_one("SELECT * FROM assessments WHERE assessment_id = ? AND user_id = ?", (assessment_id, user_id))
        if row is None:
            return None
        assets = self.db.fetch_all("SELECT asset_type, mime_type, width, height FROM assessment_assets WHERE assessment_id = ? AND user_id = ?", (assessment_id, user_id))
        return self._decode_assessment(row, assets)

    def get_asset(self, user_id: int, assessment_id: str, asset_type: str) -> tuple[Path, str] | None:
        row = self.db.fetch_one(
            "SELECT relative_path, mime_type FROM assessment_assets WHERE assessment_id = ? AND user_id = ? AND asset_type = ?",
            (assessment_id, user_id, asset_type),
        )
        if row is None:
            return None
        root = self._asset_root()
        path = (root / row["relative_path"]).resolve()
        try:
            path.relative_to(root)
        except ValueError:
            return None
        return (path, row["mime_type"]) if path.is_file() else None

    def list_assessments(self, user_id: int, module: str | None = None, page: int = 1, per_page: int = 20) -> dict[str, Any]:
        if module is not None and module not in MODULES:
            raise ValueError("Unknown assessment module filter.")
        page = max(1, int(page))
        per_page = min(100, max(1, int(per_page)))
        where = "user_id = ?" + (" AND module = ?" if module else "")
        params: tuple[Any, ...] = (user_id, module) if module else (user_id,)
        total_row = self.db.fetch_one(f"SELECT COUNT(*) AS total FROM assessments WHERE {where}", params)
        rows = self.db.fetch_all(
            f"SELECT * FROM assessments WHERE {where} ORDER BY created_at DESC, assessment_id DESC LIMIT ? OFFSET ?",
            (*params, per_page, (page - 1) * per_page),
        )
        items = []
        for row in rows:
            assets = self.db.fetch_all("SELECT asset_type, mime_type, width, height FROM assessment_assets WHERE assessment_id = ? AND user_id = ?", (row["assessment_id"], user_id))
            items.append(self._decode_assessment(row, assets))
        return {"items": items, "page": page, "per_page": per_page, "total": int(total_row["total"]), "pages": (int(total_row["total"]) + per_page - 1) // per_page}

    def dashboard(self, user_id: int) -> dict[str, Any] | None:
        profile = self.get_profile(user_id)
        if profile is None:
            return None
        rows = self.db.fetch_all("SELECT module, COUNT(*) AS count FROM assessments WHERE user_id = ? GROUP BY module", (user_id,))
        counts = {module: 0 for module in MODULES}
        counts.update({row["module"]: int(row["count"]) for row in rows})
        recent = self.list_assessments(user_id, page=1, per_page=5)["items"]
        recent = [
            {
                "id": item["id"],
                "module": item["module"],
                "created_at": item["created_at"],
                "status": item["status"],
                "patient_interpretation": item["patient_interpretation"],
                "result": {
                    "classification": item["result"].get("classification") or item["result"].get("predicted_class"),
                    "model_score": item["result"].get("model_score"),
                    "patient_interpretation": item["patient_interpretation"],
                },
                "model": {"id": item["model"].get("id"), "version": item["model"].get("version")},
            }
            for item in recent
        ]
        fields = [profile.get(key) for key in ("date_of_birth", "sex", "height_cm", "weight_kg", "smoking_status", "physical_activity")]
        completion = sum(value not in (None, "") for value in fields) / len(fields)
        latest = self.db.fetch_one(
            "SELECT input_snapshot_json, created_at FROM assessments WHERE user_id = ? AND module = 'cardiovascular' ORDER BY created_at DESC LIMIT 1",
            (user_id,),
        )
        measurements = {}
        if latest:
            inputs = json.loads(latest["input_snapshot_json"])
            measurements = {key: inputs[key] for key in ("age_years", "height", "weight", "ap_hi", "ap_lo", "bmi") if inputs.get(key) is not None}
            if measurements:
                measurements["recorded_at"] = latest["created_at"]
        return {"profile": {key: profile[key] for key in ("date_of_birth", "sex", "height_cm", "weight_kg", "smoking_status", "physical_activity")}, "profile_completion": completion, "assessment_count": sum(counts.values()), "counts_by_module": counts, "recent_assessments": recent, "latest_measurements": measurements}

    def delete_assessment(self, user_id: int, assessment_id: str) -> bool:
        row = self.db.fetch_one("SELECT assessment_id FROM assessments WHERE assessment_id = ? AND user_id = ?", (assessment_id, user_id))
        if row is None:
            return False
        with self.db.connection() as connection:
            connection.execute("DELETE FROM assessments WHERE assessment_id = ? AND user_id = ?", (assessment_id, user_id))
        # The directory is private and unique to this user's assessment.
        root = self._asset_root()
        directory = (root / str(user_id) / assessment_id).resolve()
        try:
            directory.relative_to(root)
        except ValueError:
            return True
        if directory.exists():
            shutil.rmtree(directory)
        return True

    def delete_all_assessments(self, user_id: int) -> None:
        ids = self.db.fetch_all("SELECT assessment_id FROM assessments WHERE user_id = ?", (user_id,))
        with self.db.connection() as connection:
            connection.execute("DELETE FROM assessments WHERE user_id = ?", (user_id,))
        for row in ids:
            root = self._asset_root()
            directory = (root / str(user_id) / row["assessment_id"]).resolve()
            try:
                directory.relative_to(root)
            except ValueError:
                continue
            if directory.exists():
                shutil.rmtree(directory)


patient_workspace_service = PatientWorkspaceService()
