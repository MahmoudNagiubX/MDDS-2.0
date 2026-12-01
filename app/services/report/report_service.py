from __future__ import annotations

from datetime import datetime
from io import BytesIO
import math
import re
from typing import Any, Dict, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.managers.database_manager import db_manager
from app.models.user.user import User


# MDDS 2.0 palette tokens (aligned with frontend/src/styles/tokens.css)
_MIDNIGHT = colors.HexColor("#2B2D42")
_CRIMSON = colors.HexColor("#EF233C")
_DEEP_RED = colors.HexColor("#D90429")
_INDIGO = colors.HexColor("#4E5174")
_SLATE = colors.HexColor("#8D99AE")
_TEXT_MUTED = colors.HexColor("#59647B")
_BORDER = colors.HexColor("#D1D8E3")
_SURFACE = colors.HexColor("#FFFFFF")
_SURFACE_RAISED = colors.HexColor("#F8FAFC")
_SURFACE_SUBTLE = colors.HexColor("#EDF2F4")
_ACCENT_SOFT = colors.HexColor("#FCE8EC")
_ACCENT_BORDER = colors.HexColor("#F2B8C3")
_ACCENT_TEXT = colors.HexColor("#A1021F")
_INDIGO_SOFT = colors.HexColor("#E6E8F5")
_INDIGO_BORDER = colors.HexColor("#C2C8E4")
_SUCCESS_TEXT = colors.HexColor("#166534")
_SUCCESS_SOFT = colors.HexColor("#E7F5EC")
_SUCCESS_BORDER = colors.HexColor("#B7DEC5")
_VIEWER_BG = colors.HexColor("#101118")

_INTERPRETATION_STATES = {
    "screening_finding",
    "no_pattern_detected",
    "uncertain",
    "disagreement",
    "unsupported",
    "poor_quality",
}

_RESTRICTED_BRAIN_STATES = {"disagreement", "uncertain", "unsupported", "poor_quality"}

_STATE_META = {
    "screening_finding": ("SCREENING FINDING", _ACCENT_SOFT, _ACCENT_BORDER, _ACCENT_TEXT),
    "no_pattern_detected": ("NO PATTERN DETECTED", _SUCCESS_SOFT, _SUCCESS_BORDER, _SUCCESS_TEXT),
    "uncertain": ("UNCERTAIN RESULT", _INDIGO_SOFT, _INDIGO_BORDER, _INDIGO),
    "disagreement": ("MIXED SIGNALS - NEEDS REVIEW", _INDIGO_SOFT, _INDIGO_BORDER, _INDIGO),
    "unsupported": ("UNSUPPORTED INPUT", _INDIGO_SOFT, _INDIGO_BORDER, _INDIGO),
    "poor_quality": ("INPUT QUALITY ISSUE", _INDIGO_SOFT, _INDIGO_BORDER, _INDIGO),
}

_TECHNICAL_JARGON_RE = re.compile(
    r"\b(model[_\s]?score|threshold|softmax|shap|catboost|efficientnet|u-?net|resnet|roc-?auc|f1|calibrated|training|dataset|nan)\b|\b0\.\d{2,}\b",
    re.IGNORECASE,
)

_DIABETES_AGE_BANDS = {
    1: "18–24",
    2: "25–29",
    3: "30–34",
    4: "35–39",
    5: "40–44",
    6: "45–49",
    7: "50–54",
    8: "55–59",
    9: "60–64",
    10: "65–69",
    11: "70–74",
    12: "75–79",
    13: "80 or older",
}

_DIABETES_GEN_HLTH = {
    1: "Excellent",
    2: "Very good",
    3: "Good",
    4: "Fair",
    5: "Poor",
}

_DIABETES_BINARY_FIELDS = {
    "HighBP",
    "HighChol",
    "CholCheck",
    "Smoker",
    "Stroke",
    "HeartDiseaseorAttack",
    "PhysActivity",
    "Fruits",
    "Veggies",
    "HvyAlcoholConsump",
    "AnyHealthcare",
    "NoDocbcCost",
    "DiffWalk",
}

_DIABETES_SUMMARY_ORDER = (
    "BMI",
    "HighBP",
    "HighChol",
    "CholCheck",
    "GenHlth",
    "HeartDiseaseorAttack",
    "PhysActivity",
)

_CARDIO_SUMMARY_ORDER = (
    "age_years",
    "ap_hi",
    "ap_lo",
    "bmi",
    "cholesterol",
    "gluc",
)

_KIDNEY_SUMMARY_ORDER = (
    "sc",
    "bu",
    "hemo",
    "pcv",
    "bgr",
    "bp",
    "sg",
)
# The source records `al` as nominal codes 0-5 but does not define a
# patient-readable mapping for those codes, so keep it out of patient reports.

_FIELD_LABELS = {
    "age_years": "Age",
    "gender": "Sex",
    "height": "Height",
    "weight": "Weight",
    "ap_hi": "Systolic BP",
    "ap_lo": "Diastolic BP",
    "cholesterol": "Cholesterol",
    "gluc": "Glucose",
    "smoke": "Smoking",
    "alco": "Alcohol use",
    "active": "Physical activity",
    "bmi": "BMI (derived)",
    "pulse_pressure": "Pulse pressure (derived)",
    "HighBP": "High blood pressure",
    "HighChol": "High cholesterol",
    "CholCheck": "Cholesterol check (5 yr)",
    "BMI": "Body mass index",
    "Smoker": "Smoked 100+ cigarettes",
    "Stroke": "History of stroke",
    "HeartDiseaseorAttack": "Heart disease / attack",
    "PhysActivity": "Physical activity (30d)",
    "Fruits": "Daily fruit intake",
    "Veggies": "Daily vegetable intake",
    "HvyAlcoholConsump": "Heavy alcohol use",
    "AnyHealthcare": "Healthcare coverage",
    "NoDocbcCost": "Skipped doctor due to cost",
    "GenHlth": "General health",
    "MentHlth": "Poor mental health days",
    "PhysHlth": "Poor physical health days",
    "DiffWalk": "Difficulty walking",
    "Sex": "Sex",
    "Age": "Age band",
    "Education": "Education category",
    "Income": "Income bracket",
    "age": "Age",
    "bp": "Blood pressure",
    "bgr": "Blood glucose random",
    "bu": "Blood urea",
    "sc": "Serum creatinine",
    "sod": "Sodium",
    "pot": "Potassium",
    "hemo": "Hemoglobin",
    "pcv": "Packed cell volume",
    "wc": "White blood cell count",
    "rc": "Red blood cell count",
    "sg": "Specific gravity",
    "al": "Albumin",
    "su": "Sugar",
    "rbc": "Red blood cells",
    "pc": "Pus cells",
    "pcc": "Pus cell clumps",
    "ba": "Bacteria",
    "htn": "Hypertension",
    "dm": "Diabetes mellitus",
    "cad": "Coronary artery disease",
    "appet": "Appetite",
    "pe": "Pedal edema",
    "ane": "Anemia",
}

_BRAIN_CLASS_LABELS = {
    "glioma": "Glioma",
    "meningioma": "Meningioma",
    "pituitary": "Pituitary tumor",
    "no_tumor": "No tumor",
}

_BRAIN_LEGACY_FINDINGS = {
    "glioma": "Possible glioma-like pattern noted on this MRI slice",
    "meningioma": "Possible meningioma-like pattern noted on this MRI slice",
    "pituitary": "Possible pituitary-region pattern noted on this MRI slice",
    "no_tumor": "No tumor pattern detected on this MRI slice",
}

_BRAIN_PATTERN_PHRASE = {
    "glioma": "a glioma-like pattern (a type of tumor starting in brain support cells)",
    "meningioma": "a meningioma-like pattern (a type of tumor on the membranes covering the brain)",
    "pituitary": "a pituitary-region pattern (an abnormal growth near the pituitary gland at the base of the brain)",
}


def _finite_number(value: Any) -> float | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _unit_score(value: Any) -> float | None:
    number = _finite_number(value)
    return number if number is not None and 0.0 <= number <= 1.0 else None


def _validated_brain_scores(result: Dict[str, Any]) -> dict[str, float] | None:
    raw_scores = result.get("class_scores")
    if not isinstance(raw_scores, dict) or len(raw_scores) != len(_BRAIN_CLASS_LABELS):
        return None
    if any(key not in _BRAIN_CLASS_LABELS for key in raw_scores):
        return None
    scores: dict[str, float] = {}
    for key, raw_value in raw_scores.items():
        value = _unit_score(raw_value)
        if value is None:
            return None
        scores[key] = value
    if abs(sum(scores.values()) - 1.0) > 1e-3:
        return None
    predicted = result.get("predicted_class")
    if predicted not in scores or scores[predicted] < max(scores.values()):
        return None
    raw_score = result.get("model_score")
    if raw_score is not None:
        score = _unit_score(raw_score)
        if score is None or abs(scores[predicted] - score) > 1e-6:
            return None
    return scores


def _pdf_text(value: Any) -> str:
    """Normalize text for ReportLab's WinAnsi (cp1252) built-in fonts."""
    text = str(value if value is not None else "")
    replacements = {
        "\u2212": "-",
        "\u2265": ">=",
        "\u2264": "<=",
        "\u2192": "->",
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "-",
        "\u202f": " ",
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("cp1252", "replace").decode("cp1252")


def _xml_text(value: Any) -> str:
    return escape(_pdf_text(value))


def _clean_text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _has_technical_jargon(text: str) -> bool:
    return bool(_TECHNICAL_JARGON_RE.search(text))


def _clean_next_steps(raw_steps: Any) -> list[str]:
    if not isinstance(raw_steps, (list, tuple)):
        return []
    cleaned: list[str] = []
    for item in raw_steps:
        text = _clean_text(item)
        if text and not _has_technical_jargon(text):
            cleaned.append(text)
    return cleaned


def _is_missing(value: Any) -> bool:
    if value is None or value == "" or value == "__MISSING__":
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return False


def _format_num(value: Any, decimals: int = 1) -> str:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return _pdf_text(value)
    if not math.isfinite(num):
        return "N/A"
    if num.is_integer():
        return str(int(num))
    return f"{num:.{decimals}f}".rstrip("0").rstrip(".")


def _format_input_value(module: str, key: str, raw: Any) -> str:
    if _is_missing(raw):
        return "Not provided"
    if module == "cardiovascular":
        if key == "gender":
            return {1: "Female", 2: "Male"}.get(int(float(raw)), _pdf_text(raw))
        if key in {"cholesterol", "gluc"}:
            return {1: "Normal", 2: "Above normal", 3: "Well above normal"}.get(int(float(raw)), _pdf_text(raw))
        if key in {"smoke", "alco", "active"}:
            return {0: "No", 1: "Yes"}.get(int(float(raw)), _pdf_text(raw))
        if key == "age_years":
            return f"{_format_num(raw, 0)} years"
        if key == "height":
            return f"{_format_num(raw, 1)} cm"
        if key == "weight":
            return f"{_format_num(raw, 1)} kg"
        if key in {"ap_hi", "ap_lo", "pulse_pressure"}:
            return f"{_format_num(raw, 0)} mmHg"
        if key == "bmi":
            return f"{float(raw):.1f} kg/m²"
    elif module == "diabetes":
        try:
            int_val = int(float(raw))
        except (TypeError, ValueError):
            int_val = None
        if key == "Age" and int_val is not None:
            band = _DIABETES_AGE_BANDS.get(int_val)
            return band if band else f"Band {int_val}"
        if key == "GenHlth" and int_val is not None:
            return _DIABETES_GEN_HLTH.get(int_val, _pdf_text(raw))
        if key == "Sex" and int_val is not None:
            return {0: "Female", 1: "Male"}.get(int_val, _pdf_text(raw))
        if key in _DIABETES_BINARY_FIELDS and int_val is not None:
            return {0: "No", 1: "Yes"}.get(int_val, _pdf_text(raw))
        if key == "BMI":
            return f"{_format_num(raw, 1)} kg/m²"
        if key in {"MentHlth", "PhysHlth"}:
            return f"{_format_num(raw, 0)} days"
    elif module == "kidney":
        if key == "age":
            return f"{_format_num(raw, 0)} years"
        if isinstance(raw, str):
            cleaned = raw.strip().replace("_", " ")
            if cleaned.lower() == "notpresent":
                return "Not present"
            if key == "sg":
                return cleaned
            return cleaned.capitalize()
        return _format_num(raw, 2)
    return _pdf_text(raw)


class _MddsNumberedCanvas(canvas.Canvas):
    """Canvas that stamps consistent header, footer, and Page X of Y on every page."""

    def __init__(self, *args, header_title: str = "", meta_text: str = "", short_id: str = "", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []
        self._header_title = _pdf_text(header_title)
        self._meta_text = _pdf_text(meta_text)
        self._short_id = _pdf_text(short_id)

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for page_index, state in enumerate(self._saved_page_states, start=1):
            self.__dict__.update(state)
            self._draw_chrome(page_index, total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, page_number: int, total_pages: int) -> None:
        width, height = A4
        left = 15 * mm
        right = width - 15 * mm

        self.saveState()

        # Vector MDDS 2.0 ECG emblem
        mark_size = 16.0
        mark_x = left
        mark_y = height - 14.5 * mm
        self.setFillColor(_MIDNIGHT)
        self.roundRect(mark_x, mark_y, mark_size, mark_size, 4.2, stroke=0, fill=1)
        scale = mark_size / 32.0
        self.setStrokeColor(_CRIMSON)
        self.setLineWidth(1.5)
        self.setLineCap(1)
        self.setLineJoin(1)
        ecg = self.beginPath()
        pts = [(5, 15), (10, 15), (12.5, 21), (16.5, 10), (19.5, 18), (21, 15), (27, 15)]
        ecg.moveTo(mark_x + pts[0][0] * scale, mark_y + pts[0][1] * scale)
        for px, py in pts[1:]:
            ecg.lineTo(mark_x + px * scale, mark_y + py * scale)
        self.drawPath(ecg, stroke=1, fill=0)

        # Brand wordmark + document title
        self.setFillColor(_MIDNIGHT)
        self.setFont("Helvetica-Bold", 10.5)
        self.drawString(mark_x + mark_size + 6, mark_y + 4.5, "MDDS")
        self.setFillColor(_DEEP_RED)
        self.setFont("Helvetica-Bold", 7.5)
        self.drawString(mark_x + mark_size + 37.5, mark_y + 7.5, "2.0")

        self.setFillColor(_TEXT_MUTED)
        self.setFont("Helvetica", 8.5)
        right_label = f"{self._header_title}  |  {self._meta_text}" if self._meta_text else self._header_title
        self.drawRightString(right, mark_y + 5.0, right_label)

        header_rule_y = height - 17.5 * mm
        self.setStrokeColor(_BORDER)
        self.setLineWidth(0.6)
        self.line(left, header_rule_y, right, header_rule_y)

        # Consistent footer with Page X of Y
        footer_rule_y = 13.5 * mm
        self.setStrokeColor(_BORDER)
        self.setLineWidth(0.6)
        self.line(left, footer_rule_y, right, footer_rule_y)

        self.setFillColor(_TEXT_MUTED)
        self.setFont("Helvetica", 7.8)
        self.drawString(left, 9.2 * mm, "MDDS 2.0 Patient Health Summary")
        page_label = f"Page {page_number} of {total_pages}"
        footer_right = f"ID {self._short_id}  |  {page_label}" if self._short_id else page_label
        self.drawRightString(right, 9.2 * mm, footer_right)

        self.restoreState()


class _MriPanelFlowable(Flowable):
    """Aspect-ratio-preserving matte imaging frame for MRI original, Grad-CAM, or overlay views."""

    def __init__(self, image_path: str, title: str, caption: str, width: float, frame_height: float) -> None:
        super().__init__()
        self.image_path = image_path
        self.title = _pdf_text(title)
        self.caption = _pdf_text(caption)
        self.width = width
        self.frame_height = frame_height
        self.header_h = 14.0
        self.caption_h = 22.0
        self.height = self.header_h + self.frame_height + self.caption_h

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = min(self.width, availWidth)
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()

        c.setFillColor(_MIDNIGHT)
        c.setFont("Helvetica-Bold", 9.0)
        c.drawString(0, self.height - 10.5, self.title)

        box_y = self.caption_h
        c.setFillColor(_VIEWER_BG)
        c.setStrokeColor(_BORDER)
        c.setLineWidth(0.75)
        c.roundRect(0, box_y, self.width, self.frame_height, 5, stroke=1, fill=1)

        pad = 6.0
        avail_w = max(20.0, self.width - 2 * pad)
        avail_h = max(20.0, self.frame_height - 2 * pad)
        try:
            reader = ImageReader(self.image_path)
            iw, ih = reader.getSize()
            if iw > 0 and ih > 0:
                scale = min(avail_w / float(iw), avail_h / float(ih))
                draw_w = float(iw) * scale
                draw_h = float(ih) * scale
                dx = (self.width - draw_w) / 2.0
                dy = box_y + (self.frame_height - draw_h) / 2.0
                c.drawImage(reader, dx, dy, width=draw_w, height=draw_h, preserveAspectRatio=True, mask="auto")
        except Exception:
            c.setFillColor(_SLATE)
            c.setFont("Helvetica", 8.0)
            c.drawCentredString(self.width / 2.0, box_y + self.frame_height / 2.0, "Image preview unavailable")

        c.setFillColor(_TEXT_MUTED)
        c.setFont("Helvetica", 7.5)
        words = self.caption.split()
        lines: list[str] = []
        current: list[str] = []
        max_chars = max(32, int(self.width / 4.0))
        for word in words:
            candidate = " ".join(current + [word])
            if len(candidate) <= max_chars:
                current.append(word)
            else:
                lines.append(" ".join(current))
                current = [word]
        if current:
            lines.append(" ".join(current))
        cy = box_y - 9.5
        for line in lines[:2]:
            c.drawString(0, cy, line)
            cy -= 9.5

        c.restoreState()


class ReportService:
    """Handles creation of patient-friendly PDF summaries for assessments and legacy logs."""

    def _row_to_log_dict(self, row) -> Dict[str, Any]:
        if hasattr(row, "keys"):
            return dict(row)
        return {
            "id": row[0],
            "user_id": row[1],
            "model_type": row[2],
            "input_summary": row[3],
            "prediction_result": row[4],
            "probability": row[5],
            "created_at": row[6],
        }

    def get_prediction_for_user(
        self,
        log_id: int,
        user_id: int,
        model_type: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        params = [log_id, user_id]
        query = """
            SELECT id, user_id, model_type, input_summary,
                   prediction_result, probability, created_at
            FROM prediction_logs
            WHERE id = ? AND user_id = ?
        """
        if model_type:
            query += " AND model_type = ?"
            params.append(model_type)
        row = db_manager.fetch_one(query, tuple(params))
        return None if row is None else self._row_to_log_dict(row)

    def _format_datetime(self, value: Any) -> str:
        if not value:
            return "N/A"
        if isinstance(value, datetime):
            return value.strftime("%d %b %Y, %H:%M")
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            suffix = " UTC" if dt.tzinfo is not None else ""
            return dt.strftime("%d %b %Y, %H:%M") + suffix
        except Exception:
            return _pdf_text(value)

    @staticmethod
    def _styles() -> dict[str, ParagraphStyle]:
        return {
            "eyebrow": ParagraphStyle(
                "MddsEyebrow",
                fontName="Helvetica-Bold",
                fontSize=8.0,
                leading=10.5,
                textColor=_DEEP_RED,
                spaceAfter=3,
            ),
            "title": ParagraphStyle(
                "MddsTitle",
                fontName="Helvetica-Bold",
                fontSize=19,
                leading=23,
                textColor=_MIDNIGHT,
                spaceAfter=3,
            ),
            "subtitle": ParagraphStyle(
                "MddsSubtitle",
                fontName="Helvetica",
                fontSize=9.2,
                leading=12.5,
                textColor=_TEXT_MUTED,
            ),
            "finding": ParagraphStyle(
                "MddsFinding",
                fontName="Helvetica-Bold",
                fontSize=15.5,
                leading=19.5,
                textColor=_MIDNIGHT,
                spaceAfter=6,
            ),
            "subhead": ParagraphStyle(
                "MddsSubhead",
                fontName="Helvetica-Bold",
                fontSize=9.5,
                leading=13,
                textColor=_MIDNIGHT,
                spaceAfter=2,
            ),
            "section_head": ParagraphStyle(
                "MddsSectionHead",
                fontName="Helvetica-Bold",
                fontSize=11.5,
                leading=15,
                textColor=_MIDNIGHT,
                spaceAfter=4,
            ),
            "body": ParagraphStyle(
                "MddsBody",
                fontName="Helvetica",
                fontSize=9.8,
                leading=14.2,
                textColor=_MIDNIGHT,
            ),
            "bullet": ParagraphStyle(
                "MddsBullet",
                fontName="Helvetica",
                fontSize=9.8,
                leading=14.0,
                leftIndent=10,
                firstLineIndent=-8,
                textColor=_MIDNIGHT,
                spaceAfter=3,
            ),
            "muted": ParagraphStyle(
                "MddsMuted",
                fontName="Helvetica",
                fontSize=9.0,
                leading=13.0,
                textColor=_TEXT_MUTED,
            ),
            "kv_label": ParagraphStyle(
                "MddsKvLabel",
                fontName="Helvetica",
                fontSize=9.2,
                leading=12.0,
                textColor=_TEXT_MUTED,
            ),
            "kv_val": ParagraphStyle(
                "MddsKvVal",
                fontName="Helvetica-Bold",
                fontSize=9.2,
                leading=12.0,
                textColor=_MIDNIGHT,
                alignment=2,
            ),
        }

    @staticmethod
    def _relevant_inputs(module: str, assessment: Dict[str, Any]) -> tuple[list[tuple[str, str]], str | None]:
        inputs = assessment.get("inputs") or {}
        result = assessment.get("result") or {}
        merged = dict(inputs)
        for derived_key in ("derived", "derived_features"):
            if isinstance(result.get(derived_key), dict):
                for k, v in result[derived_key].items():
                    merged.setdefault(k, v)
            if isinstance(assessment.get(derived_key), dict):
                for k, v in assessment[derived_key].items():
                    merged.setdefault(k, v)

        if module == "cardiovascular":
            rows = []
            for key in _CARDIO_SUMMARY_ORDER:
                if key in merged and not _is_missing(merged[key]):
                    rows.append((_FIELD_LABELS.get(key, key.replace("_", " ").title()), _format_input_value(module, key, merged[key])))
            return rows, None

        if module == "diabetes":
            rows = []
            for key in _DIABETES_SUMMARY_ORDER:
                if key in merged and not _is_missing(merged[key]):
                    rows.append((_FIELD_LABELS.get(key, key), _format_input_value(module, key, merged[key])))
            return rows, None

        if module == "kidney":
            rows = []
            for key in _KIDNEY_SUMMARY_ORDER:
                if key in merged and not _is_missing(merged[key]):
                    rows.append((_FIELD_LABELS.get(key, key.replace("_", " ").title()), _format_input_value(module, key, merged[key])))
            return rows, None

        rows = []
        for key, val in merged.items():
            if not _is_missing(val) and not isinstance(val, (dict, list)):
                rows.append((key.replace("_", " ").title(), _pdf_text(val)))
        return rows[:12], None

    @staticmethod
    def _legacy_patient_interpretation(module: str, assessment: Dict[str, Any]) -> dict[str, Any]:
        status = str(assessment.get("status") or "complete").lower()
        result = assessment.get("result") or {}
        classification = str(result.get("classification") or "")
        provided_steps = _clean_next_steps(result.get("next_steps") or assessment.get("next_steps"))
        raw_reason = _clean_text(result.get("reason") or result.get("message"))
        safe_reason = raw_reason if raw_reason and not _has_technical_jargon(raw_reason) else ""

        if status == "failed" or classification == "failed":
            return {
                "state": "uncertain",
                "main_finding": "Screening could not be completed",
                "what_it_means": safe_reason or "This screening check did not finish, so no result summary is available.",
                "what_to_do_next": provided_steps or [
                    "Review your entered information or scan and try again.",
                    "Contact a healthcare professional if you have health concerns or symptoms.",
                ],
                "important_note": "This screening tool does not provide a medical diagnosis.",
            }

        if status == "indeterminate" or classification == "indeterminate":
            return {
                "state": "uncertain",
                "main_finding": "Screening result is uncertain",
                "what_it_means": safe_reason or "The submitted information fell outside the range this screening check can summarize reliably.",
                "what_to_do_next": provided_steps or [
                    "Review your recorded information with a qualified healthcare professional."
                ],
                "important_note": "An uncertain screening result does not rule a condition in or out.",
            }

        if module == "brain":
            predicted = str(result.get("predicted_class") or "")
            score = _unit_score(result.get("model_score"))
            has_invalid_score = result.get("model_score") is not None and score is None
            has_invalid_class_scores = result.get("class_scores") is not None and _validated_brain_scores(result) is None
            if predicted not in _BRAIN_CLASS_LABELS or has_invalid_score or has_invalid_class_scores:
                return {
                    "state": "uncertain",
                    "main_finding": "MRI screening result is uncertain",
                    "what_it_means": "This MRI record could not be summarized consistently. Please have the original scan reviewed directly by a specialist.",
                    "what_to_do_next": provided_steps or [
                        "Share the original MRI scan with a qualified radiologist or neurologist.",
                        "Seek medical attention promptly if you have new or worsening symptoms.",
                    ],
                    "important_note": "Only a radiologist and your doctor can interpret a brain MRI scan.",
                }

            seg = assessment.get("segmentation") or result.get("segmentation") or {}
            seg_status = str(seg.get("status") or "").lower()
            seg_pixels_raw = seg.get("mask_pixel_count")
            seg_pixels = int(seg_pixels_raw) if seg_pixels_raw is not None and str(seg_pixels_raw).strip() != "" else None
            has_seg_asset = any(
                isinstance(asset, dict) and asset.get("asset_type") in {"segmentation_overlay", "mask"}
                for asset in (assessment.get("assets") or [])
            )
            has_non_empty_seg_evidence = (
                has_seg_asset
                or (seg_pixels is not None and seg_pixels > 0)
                or (seg_status == "available" and seg_pixels is None)
            )

            if predicted == "no_tumor":
                if has_non_empty_seg_evidence:
                    return {
                        "state": "disagreement",
                        "main_finding": "Automated MRI checks did not agree",
                        "what_it_means": "Different automated checks on this MRI slice produced mixed signals, so a clear result cannot be stated.",
                        "what_to_do_next": [
                            "Have the original MRI scan reviewed directly by a qualified radiologist or neurologist.",
                            "Do not rely on automated highlights or summaries to rule out a finding.",
                        ],
                        "important_note": "Only a specialist reviewing your full MRI study can resolve conflicting automated checks.",
                    }
                return {
                    "state": "no_pattern_detected",
                    "main_finding": _BRAIN_LEGACY_FINDINGS["no_tumor"],
                    "what_it_means": "The automated check did not see one of the three specific tumor patterns it looks for in this single 2D slice. This cannot rule out a tumor or evaluate every brain condition.",
                    "what_to_do_next": provided_steps or [
                        "Have a qualified radiologist or neurologist review your complete MRI scan.",
                        "Contact a doctor promptly if you have headaches, vision changes, seizures, or other symptoms.",
                    ],
                    "important_note": "No tumor pattern detected on this screening slice cannot rule out a tumor or other medical conditions.",
                }

            empty_mask = seg_status == "empty_mask" or (seg_status == "available" and seg_pixels == 0)
            if empty_mask:
                return {
                    "state": "disagreement",
                    "main_finding": "Automated MRI checks did not agree",
                    "what_it_means": "The image classifier flagged a possible tumor-like pattern, but no matching region was highlighted on this slice. This result is inconclusive and cannot confirm or rule out a tumor.",
                    "what_to_do_next": [
                        "Have the original MRI scan reviewed directly by a qualified radiologist or neurologist.",
                        "Do not rely on an empty highlight or automated label to rule a finding in or out.",
                    ],
                    "important_note": "An empty highlight or disagreement between automated checks cannot confirm or rule out a tumor.",
                }

            has_available_non_empty_overlay = (
                seg_status == "available"
                and ((seg_pixels is not None and seg_pixels > 0) or (seg_pixels is None and has_seg_asset))
            )
            if not has_available_non_empty_overlay:
                return {
                    "state": "uncertain",
                    "main_finding": "MRI screening result is uncertain",
                    "what_it_means": "The automated region overlay is unavailable or missing for this scan, so a single-slice classification check alone is inconclusive.",
                    "what_to_do_next": [
                        "Have the original MRI scan reviewed directly by a qualified radiologist or neurologist.",
                        "Seek medical attention promptly if you notice new or worsening symptoms.",
                    ],
                    "important_note": "Without a supporting overlay, an automated MRI check is inconclusive and cannot confirm or rule out a tumor.",
                }

            pattern_phrase = _BRAIN_PATTERN_PHRASE.get(predicted, "a tumor-like pattern")
            return {
                "state": "screening_finding",
                "main_finding": _BRAIN_LEGACY_FINDINGS.get(predicted, "MRI screening finding noted"),
                "what_it_means": (
                    f"The automated image check saw visual features resembling {pattern_phrase} on this 2D MRI slice. "
                    "Any highlighted overlay is a visual aid only and must not be treated as confirming a tumor or a diagnosis."
                ),
                "what_to_do_next": provided_steps or [
                    "Have this MRI scan reviewed by a qualified radiologist and your doctor.",
                    "Share the original imaging study from your scan center rather than relying only on an automated view.",
                ],
                "important_note": "This automated check is not a diagnosis. A highlighted overlay is a visual aid only and does not confirm a tumor.",
            }

        score = _unit_score(result.get("model_score"))
        threshold_raw = result.get("decision_threshold")
        threshold = _unit_score(threshold_raw)
        positive = classification == "screen_positive"
        if (
            classification not in {"screen_positive", "screen_negative"}
            or score is None
            or (threshold_raw is not None and threshold is None)
            or (threshold is not None and (score >= threshold) != positive)
        ):
            return {
                "state": "uncertain",
                "main_finding": "Screening result is uncertain",
                "what_it_means": "This stored record could not be verified for a reliable summary.",
                "what_to_do_next": provided_steps or [
                    "Review your recorded health details with a qualified healthcare professional."
                ],
                "important_note": "An uncertain screening result does not rule a condition in or out.",
            }

        tabular_copy = {
            "cardiovascular": (
                {
                    "main_finding": "Cardiovascular screening finding noted",
                    "what_it_means": "Based on the health details entered, this screening flagged a pattern that deserves review with a clinician. It does not measure 10-year heart event risk or confirm heart disease.",
                    "what_to_do_next": [
                        "Share this summary and your blood pressure or cholesterol readings with a doctor.",
                        "Seek urgent medical care right away for chest pain, shortness of breath, dizziness, or fainting.",
                    ],
                    "important_note": "This screening summary is not a diagnosis and does not replace a clinical evaluation.",
                }
                if positive
                else {
                    "main_finding": "This check did not flag a cardiovascular screening pattern",
                    "what_it_means": "This check did not flag a cardiovascular pattern in the details entered. A screening check cannot rule out cardiovascular disease or estimate long-term risk.",
                    "what_to_do_next": [
                        "Keep up with routine check-ups and discuss blood pressure and lab targets with your doctor.",
                        "Seek prompt medical care if you notice chest discomfort, breathlessness, or other symptoms.",
                    ],
                    "important_note": "A clear screening result does not rule out cardiovascular conditions.",
                }
            ),
            "diabetes": (
                {
                    "main_finding": "Diabetes or prediabetes screening finding noted",
                    "what_it_means": "Your survey answers matched a screening pattern linked with diabetes or prediabetes. Because this is based on survey answers rather than a blood test, it cannot tell whether you have diabetes.",
                    "what_to_do_next": [
                        "Ask a healthcare professional whether blood sugar testing (such as fasting glucose or HbA1c) is right for you.",
                        "Bring this summary to your next medical appointment.",
                    ],
                    "important_note": "This survey screening is not a blood glucose or HbA1c test and is not a diagnosis.",
                }
                if positive
                else {
                    "main_finding": "Your answers did not flag a diabetes or prediabetes pattern",
                    "what_it_means": "Your survey answers did not flag a diabetes or prediabetes pattern. Survey screening cannot replace blood sugar tests.",
                    "what_to_do_next": [
                        "Discuss routine blood sugar screening with a healthcare professional at your regular visits.",
                        "Consult a clinician if you notice unusual thirst, frequent urination, or unexplained fatigue.",
                    ],
                    "important_note": "This survey check does not measure blood sugar and cannot rule out diabetes.",
                }
            ),
            "kidney": (
                {
                    "main_finding": "Kidney health screening finding noted",
                    "what_it_means": "The lab and health details entered matched a pattern flagged by this kidney screening tool. It does not estimate kidney function (eGFR) or determine kidney disease stage.",
                    "what_to_do_next": [
                        "Review this summary and your recent blood or urine lab values with a doctor.",
                        "Seek medical advice promptly if you notice swelling, changes in urination, or persistent fatigue.",
                    ],
                    "important_note": "This screening result does not diagnose kidney disease, stage CKD, or calculate eGFR.",
                }
                if positive
                else {
                    "main_finding": "This check did not flag a kidney health screening pattern",
                    "what_it_means": "This check did not flag a kidney pattern in the values entered. Only clinical laboratory testing and a physician review can evaluate kidney function.",
                    "what_to_do_next": [
                        "Review your routine lab results with a clinician if you are monitoring kidney health.",
                        "Consult a healthcare professional promptly if you have new symptoms or abnormal lab results.",
                    ],
                    "important_note": "A clear screening result does not rule out kidney disease or replace laboratory eGFR testing.",
                }
            ),
        }
        chosen = tabular_copy.get(
            module,
            {
                "main_finding": "Screening finding noted" if positive else "This check did not flag a screening pattern",
                "what_it_means": (
                    "This screening flagged a pattern based on the entered information."
                    if positive
                    else "The entered information did not trigger this screening flag."
                ),
                "what_to_do_next": ["Discuss these results with a qualified healthcare professional."],
                "important_note": "This screening output is not a medical diagnosis.",
            },
        )
        return {
            "state": "screening_finding" if positive else "no_pattern_detected",
            "main_finding": chosen["main_finding"],
            "what_it_means": chosen["what_it_means"],
            "what_to_do_next": provided_steps or chosen["what_to_do_next"],
            "important_note": chosen["important_note"],
        }

    @classmethod
    def _resolve_patient_interpretation(cls, assessment: Dict[str, Any]) -> dict[str, Any]:
        module = str(assessment.get("module") or "").lower()
        raw = assessment.get("patient_interpretation")
        if isinstance(raw, dict):
            raw_state = _clean_text(raw.get("state"))
            raw_finding = _clean_text(raw.get("main_finding"))
            if raw_state in _INTERPRETATION_STATES or raw_finding:
                state = raw_state if raw_state in _INTERPRETATION_STATES else "uncertain"
                main_finding = raw_finding
                if not main_finding:
                    if module == "brain" and state in _RESTRICTED_BRAIN_STATES:
                        main_finding = {
                            "disagreement": "Automated MRI checks did not agree",
                            "unsupported": "Unsupported MRI input",
                            "poor_quality": "MRI image quality is too limited to interpret",
                        }.get(state, "MRI screening result is uncertain")
                    elif state == "no_pattern_detected":
                        main_finding = "No screening pattern noted"
                    elif state == "unsupported":
                        main_finding = "Unsupported screening input"
                    elif state == "poor_quality":
                        main_finding = "Input quality issue"
                    else:
                        main_finding = "Screening result summary"

                what_it_means = (
                    _clean_text(raw.get("what_it_means"))
                    or "Review this screening summary with a qualified healthcare professional."
                )
                raw_steps = raw.get("what_to_do_next")
                if isinstance(raw_steps, (list, tuple)):
                    what_to_do_next = [
                        _clean_text(step)
                        for step in raw_steps
                        if isinstance(step, str) and _clean_text(step)
                    ]
                else:
                    what_to_do_next = ["Discuss this screening summary with a qualified healthcare professional."]

                note_val = raw.get("important_note")
                important_note = _clean_text(note_val) or None if isinstance(note_val, str) else None

                return {
                    "state": state,
                    "main_finding": main_finding,
                    "leading_pattern": (
                        raw.get("leading_pattern")
                        if module == "brain" and state == "disagreement"
                        and raw.get("leading_pattern") in ("Glioma", "Meningioma", "Pituitary tumor")
                        else None
                    ),
                    "what_it_means": what_it_means,
                    "what_to_do_next": what_to_do_next,
                    "important_note": important_note,
                    "has_canonical_interpretation": True,
                }

        fallback = cls._legacy_patient_interpretation(module, assessment)
        fallback["has_canonical_interpretation"] = False
        return fallback

    @classmethod
    def _finding_summary(cls, module: str, assessment: Dict[str, Any]) -> tuple[str, str, bool]:
        enriched = dict(assessment)
        if module and not enriched.get("module"):
            enriched["module"] = module
        interpretation = cls._resolve_patient_interpretation(enriched)
        return (
            interpretation["main_finding"],
            interpretation["what_it_means"],
            interpretation["state"] == "screening_finding",
        )

    def _build_card(
        self,
        content_flowables: list[Any],
        width: float,
        bg=_SURFACE,
        border=_BORDER,
        pad_v: float = 10,
        pad_h: float = 12,
    ) -> Table:
        table = Table([[content_flowables]], colWidths=[width])
        table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), bg),
                ("BOX", (0, 0), (-1, -1), 0.75, border),
                ("LEFTPADDING", (0, 0), (-1, -1), pad_h),
                ("RIGHTPADDING", (0, 0), (-1, -1), pad_h),
                ("TOPPADDING", (0, 0), (-1, -1), pad_v),
                ("BOTTOMPADDING", (0, 0), (-1, -1), pad_v),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ])
        )
        return table

    def _build_kv_grid(self, rows: list[tuple[str, str]], total_width: float, styles: dict[str, ParagraphStyle]) -> Table:
        half_w = total_width / 2.0
        col_widths = [half_w * 0.57, half_w * 0.43, half_w * 0.57, half_w * 0.43]
        table_data = []
        for idx in range(0, len(rows), 2):
            l_key, l_val = rows[idx]
            if idx + 1 < len(rows):
                r_key, r_val = rows[idx + 1]
            else:
                r_key, r_val = "", ""
            table_data.append([
                Paragraph(_xml_text(l_key), styles["kv_label"]),
                Paragraph(_xml_text(l_val), styles["kv_val"]),
                Paragraph(_xml_text(r_key), styles["kv_label"]),
                Paragraph(_xml_text(r_val), styles["kv_val"]),
            ])

        table = Table(table_data, colWidths=col_widths)
        style_cmds = [
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LINEBELOW", (0, 0), (-1, -2), 0.4, _SURFACE_SUBTLE),
            ("LINEBEFORE", (2, 0), (2, -1), 0.5, _BORDER),
        ]
        for r_idx in range(len(table_data)):
            if r_idx % 2 == 1:
                style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), _SURFACE_RAISED))
        table.setStyle(TableStyle(style_cmds))
        return table

    def _build_summary_and_steps(
        self,
        interpretation: dict[str, Any],
        usable_width: float,
        styles: dict[str, ParagraphStyle],
    ) -> list[Any]:
        state = interpretation["state"]
        state_label, card_bg, card_border, eyebrow_color = _STATE_META.get(state, _STATE_META["uncertain"])
        eyebrow_style = ParagraphStyle(
            "MddsStateEyebrow",
            parent=styles["eyebrow"],
            textColor=eyebrow_color,
        )

        finding_inner: list[Any] = [
            Paragraph(_xml_text(state_label), eyebrow_style),
            Paragraph(_xml_text(interpretation["main_finding"]), styles["finding"]),
            Paragraph("What this means", styles["subhead"]),
            Paragraph(_xml_text(interpretation["what_it_means"]), styles["body"]),
        ]
        if interpretation.get("leading_pattern"):
            finding_inner.insert(
                2, Paragraph(
                    "Leading classifier pattern: " + _xml_text(interpretation["leading_pattern"]),
                    styles["subhead"],
                ),
            )
        story: list[Any] = [
            KeepTogether([self._build_card(finding_inner, usable_width, bg=card_bg, border=card_border, pad_v=11, pad_h=13)]),
            Spacer(1, 10),
        ]

        if interpretation.get("what_to_do_next"):
            steps_inner: list[Any] = [
                Paragraph("What to do next", styles["section_head"]),
            ]
            for step in interpretation["what_to_do_next"]:
                steps_inner.append(Paragraph(f"-  {_xml_text(step)}", styles["bullet"]))
            story.append(KeepTogether([self._build_card(steps_inner, usable_width, bg=_SURFACE, border=_BORDER, pad_v=10, pad_h=13)]))
            story.append(Spacer(1, 10))
        return story

    def _build_brain_story(
        self,
        assessment: Dict[str, Any],
        asset_paths: Dict[str, Any],
        usable_width: float,
        styles: dict[str, ParagraphStyle],
        interpretation: dict[str, Any] | None = None,
    ) -> list[Any]:
        interpretation = interpretation or self._resolve_patient_interpretation(assessment)
        story: list[Any] = []
        result = assessment.get("result") or {}
        predicted_class = str(result.get("predicted_class") or "")

        gap = 8 * mm
        col_w = (usable_width - gap) / 2.0
        img_meta = result.get("image") or assessment.get("inputs", {}).get("image") or {}
        dim_label = ""
        if isinstance(img_meta, dict) and img_meta.get("width") and img_meta.get("height"):
            dim_label = f" ({int(img_meta['width'])} x {int(img_meta['height'])} px)"

        orig_path = asset_paths.get("original")
        if orig_path:
            left_panel: list[Any] = [
                _MriPanelFlowable(
                    str(orig_path),
                    "Original 2D MRI slice",
                    f"Submitted slice as uploaded{dim_label}; unannotated.",
                    col_w - 16,
                    frame_height=124,
                )
            ]
        else:
            left_panel = [
                Paragraph("MRI SLICE", styles["eyebrow"]),
                Paragraph("Original 2D MRI slice", styles["section_head"]),
                Paragraph("The original image is not attached to this report.", styles["muted"]),
            ]

        explanation = assessment.get("explanation") or {}
        cam_status = str(explanation.get("status") or "").lower()
        cam_path = asset_paths.get("gradcam_overlay") or asset_paths.get("gradcam")
        if cam_status == "available" and cam_path:
            right_panel: list[Any] = [
                _MriPanelFlowable(
                    str(cam_path),
                    "Image attention",
                    "Shows areas the image check focused on; does not outline a lesion.",
                    col_w - 16,
                    frame_height=124,
                )
            ]
        else:
            right_panel = [
                Paragraph("IMAGE ATTENTION", styles["eyebrow"]),
                Paragraph("Image attention", styles["section_head"]),
                Paragraph("The image attention view is not available for this report.", styles["muted"]),
            ]

        row1 = Table([[left_panel, "", right_panel]], colWidths=[col_w, gap, col_w])
        row1.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (0, 0), _SURFACE),
                ("BOX", (0, 0), (0, 0), 0.75, _BORDER),
                ("LEFTPADDING", (0, 0), (0, 0), 8),
                ("RIGHTPADDING", (0, 0), (0, 0), 8),
                ("TOPPADDING", (0, 0), (0, 0), 8),
                ("BOTTOMPADDING", (0, 0), (0, 0), 8),
                ("BACKGROUND", (2, 0), (2, 0), _SURFACE),
                ("BOX", (2, 0), (2, 0), 0.75, _BORDER),
                ("LEFTPADDING", (2, 0), (2, 0), 8),
                ("RIGHTPADDING", (2, 0), (2, 0), 8),
                ("TOPPADDING", (2, 0), (2, 0), 8),
                ("BOTTOMPADDING", (2, 0), (2, 0), 8),
                ("LEFTPADDING", (1, 0), (1, 0), 0),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
                ("TOPPADDING", (1, 0), (1, 0), 0),
                ("BOTTOMPADDING", (1, 0), (1, 0), 0),
            ])
        )
        story.append(KeepTogether([row1]))
        story.append(Spacer(1, 10))

        seg = assessment.get("segmentation") or result.get("segmentation") or {}
        seg_status = str(seg.get("status") or "").lower()
        seg_pixels = seg.get("mask_pixel_count")
        seg_path = asset_paths.get("segmentation_overlay") or asset_paths.get("mask")

        has_canonical = bool(interpretation.get("has_canonical_interpretation"))
        is_restricted = interpretation["state"] in _RESTRICTED_BRAIN_STATES
        is_no_pattern = (
            interpretation["state"] == "no_pattern_detected"
            if has_canonical
            else predicted_class == "no_tumor"
        )

        if is_restricted and (predicted_class == "no_tumor" or seg_status in {"not_run_no_tumor_class", "hidden_on_disagreement"}):
            seg_inner: list[Any] = [
                Paragraph("HIGHLIGHTED REGION OVERLAY", styles["eyebrow"]),
                Paragraph("Overlay not shown", styles["section_head"]),
                Paragraph(
                    "Region highlighting is not shown because automated checks did not produce a consistent summary. Have a specialist review the original scan.",
                    styles["body"],
                ),
            ]
        elif is_no_pattern or seg_status == "not_run_no_tumor_class":
            seg_inner = [
                Paragraph("HIGHLIGHTED REGION OVERLAY", styles["eyebrow"]),
                Paragraph("Overlay not shown", styles["section_head"]),
                Paragraph(
                    "Region highlighting was not generated because no tumor pattern was detected on this slice. An unhighlighted scan does not rule out disease.",
                    styles["body"],
                ),
            ]
        elif seg_status == "empty_mask" or (seg_pixels is not None and int(seg_pixels) == 0):
            seg_inner = [
                Paragraph("HIGHLIGHTED REGION OVERLAY", styles["eyebrow"]),
                Paragraph("No region highlighted", styles["section_head"]),
                Paragraph(
                    "No area was highlighted by the automated overlay tool. An empty highlight does not rule out disease or replace radiologist review.",
                    styles["body"],
                ),
            ]
        elif seg_status == "available" and seg_path and (seg_pixels is None or int(seg_pixels) > 0):
            seg_inner = [
                _MriPanelFlowable(
                    str(seg_path),
                    "Highlighted region overlay",
                    "Automated visual aid only; does not confirm a tumor or measure its size.",
                    usable_width - 26,
                    frame_height=124,
                )
            ]
        else:
            seg_inner = [
                Paragraph("HIGHLIGHTED REGION OVERLAY", styles["eyebrow"]),
                Paragraph("Highlighted overlay unavailable", styles["section_head"]),
                Paragraph("No region overlay image is attached to this report.", styles["muted"]),
            ]

        story.append(KeepTogether([self._build_card(seg_inner, usable_width, bg=_SURFACE, border=_BORDER, pad_v=9, pad_h=13)]))
        return story

    def _build_tabular_story(
        self,
        module: str,
        assessment: Dict[str, Any],
        usable_width: float,
        styles: dict[str, ParagraphStyle],
    ) -> list[Any]:
        input_rows, _ = self._relevant_inputs(module, assessment)
        inputs_inner: list[Any] = [
            Paragraph("RECORDED INFORMATION", styles["eyebrow"]),
            Paragraph("Key recorded health details", styles["section_head"]),
        ]
        if input_rows:
            inputs_inner.append(self._build_kv_grid(input_rows, usable_width - 26, styles))
        else:
            inputs_inner.append(Paragraph("No individual recorded values were attached to this summary.", styles["muted"]))
        return [KeepTogether([self._build_card(inputs_inner, usable_width, bg=_SURFACE, border=_BORDER, pad_v=9, pad_h=13)])]

    def _build_limitations_card(
        self,
        module: str,
        assessment: Dict[str, Any],
        interpretation: dict[str, Any],
        usable_width: float,
        styles: dict[str, ParagraphStyle],
    ) -> Table | None:
        state = interpretation["state"]
        has_canonical = bool(interpretation.get("has_canonical_interpretation"))
        important_note = _clean_text(interpretation.get("important_note"))
        is_restricted = state in _RESTRICTED_BRAIN_STATES

        seg = assessment.get("segmentation") or (assessment.get("result") or {}).get("segmentation") or {}
        seg_status = str(seg.get("status") or "").lower()
        seg_pixels = seg.get("mask_pixel_count")
        is_empty_mask = module == "brain" and (
            seg_status == "empty_mask"
            or (seg_status == "available" and seg_pixels is not None and int(seg_pixels) == 0)
        )
        is_brain_disagreement = module == "brain" and state == "disagreement"

        notes: list[str] = []
        if has_canonical:
            if important_note:
                notes.append(important_note)
        elif (module == "brain" or is_restricted) and important_note:
            notes.append(important_note)

        if is_restricted and not notes:
            if state == "disagreement":
                notes.append(
                    "Automated MRI checks disagreed on this slice, so neither the summary nor image overlays can confirm or exclude a finding."
                    if module == "brain"
                    else "Automated checks did not agree clearly on the entered record; review your actual values with a clinician."
                )
            elif state == "unsupported":
                notes.append(
                    "This input falls outside what this screening tool supports and could not be evaluated reliably."
                )
            elif state == "poor_quality":
                notes.append(
                    "Input quality was too limited for a reliable automated check; submit a clearer input or ask a clinician to review the original scan."
                )
            else:
                notes.append(
                    "Automated checks on this 2D MRI slice were uncertain; only a specialist can interpret your complete scan."
                    if module == "brain"
                    else "The submitted values could not be summarized with certainty; a clinician should review your measurements directly."
                )

        if is_brain_disagreement and not any(
            term in text.lower() for text in notes for term in ("disagree", "mixed", "conflict")
        ):
            notes.append(
                "Automated MRI checks disagreed on this slice; rely on a radiologist's review rather than automated highlights or labels."
            )

        if is_empty_mask and not any(
            term in text.lower() for text in notes for term in ("empty", "no region", "no area", "unhighlighted")
        ):
            notes.append(
                "No region was highlighted by the automated overlay; an empty highlight does not rule out a tumor or other disease."
            )

        if not notes:
            return None

        eyebrow = "IMPORTANT NOTE" if not is_restricted and not is_empty_mask else "IMPORTANT LIMITATIONS"
        inner: list[Any] = [Paragraph(eyebrow, styles["eyebrow"])]
        for text in notes:
            inner.append(Paragraph(_xml_text(text), styles["body"]))
        return self._build_card(inner, usable_width, bg=_SURFACE_RAISED, border=_BORDER, pad_v=9, pad_h=13)

    def generate_assessment_report(
        self,
        assessment: Dict[str, Any],
        asset_paths: Dict[str, Any] | None = None,
    ) -> BytesIO:
        """Create a patient-friendly MDDS 2.0 PDF summary from a stored assessment."""
        asset_paths = asset_paths or {}
        module = str(assessment.get("module") or "")
        module_titles = {
            "cardiovascular": "Cardiovascular Screening Summary",
            "diabetes": "Diabetes & Prediabetes Screening Summary",
            "kidney": "Kidney Health Screening Summary",
            "brain": "Brain MRI Screening Summary",
        }
        title = module_titles.get(module, "MDDS 2.0 Health Screening Summary")
        short_titles = {
            "cardiovascular": "Cardiovascular summary",
            "diabetes": "Diabetes summary",
            "kidney": "Kidney summary",
            "brain": "Brain MRI summary",
        }
        created_text = self._format_datetime(assessment.get("created_at"))
        raw_id = str(assessment.get("id") or "")
        short_id = (raw_id[:8] if len(raw_id) > 8 else raw_id).rstrip("-")
        patient_name = _clean_text(
            assessment.get("patient_name")
            or assessment.get("username")
            or (assessment.get("patient") or {}).get("username")
        )

        interpretation = self._resolve_patient_interpretation(assessment)
        state_label = _STATE_META.get(interpretation["state"], _STATE_META["uncertain"])[0].title()

        meta_parts = [f"Recorded {created_text}"]
        if patient_name:
            meta_parts.append(f"Patient: {patient_name}")
        if short_id:
            meta_parts.append(f"Record {short_id}")
        meta_parts.append(state_label)

        buffer = BytesIO()
        usable_width = A4[0] - 30 * mm
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=15 * mm,
            rightMargin=15 * mm,
            topMargin=22 * mm,
            bottomMargin=18 * mm,
            title=_pdf_text(f"MDDS 2.0 - {title}"),
            author="MDDS 2.0",
        )

        styles = self._styles()
        story: list[Any] = []

        header_table = Table(
            [[
                [
                    Paragraph(_xml_text(title), styles["title"]),
                    Paragraph(_xml_text("  |  ".join(meta_parts)), styles["subtitle"]),
                ]
            ]],
            colWidths=[usable_width],
        )
        header_table.setStyle(
            TableStyle([
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LINEBELOW", (0, 0), (-1, -1), 1.0, _MIDNIGHT),
            ])
        )
        story.append(header_table)
        story.append(Spacer(1, 10))

        story.extend(self._build_summary_and_steps(interpretation, usable_width, styles))

        if module == "brain":
            story.extend(self._build_brain_story(assessment, asset_paths, usable_width, styles, interpretation=interpretation))
        else:
            story.extend(self._build_tabular_story(module, assessment, usable_width, styles))

        limitations_card = self._build_limitations_card(module, assessment, interpretation, usable_width, styles)
        if limitations_card is not None:
            story.append(Spacer(1, 10))
            story.append(KeepTogether([limitations_card]))

        def _make_canvas(*args, **kwargs):
            return _MddsNumberedCanvas(
                *args,
                header_title=short_titles.get(module, "Screening summary"),
                meta_text=created_text,
                short_id=short_id,
                **kwargs,
            )

        doc.build(story, canvasmaker=_make_canvas)
        buffer.seek(0)
        return buffer

    def generate_heart_report(self, user: User, log: Dict[str, Any]) -> BytesIO:
        """Generate a patient-friendly summary PDF for a legacy heart prediction log."""
        raw_band = str(log.get("prediction_result") or "").strip().lower()
        positive = raw_band in {"high", "medium", "positive", "screen_positive"}
        assessment = {
            "id": str(log.get("id") or ""),
            "module": "cardiovascular",
            "created_at": log.get("created_at"),
            "patient_name": getattr(user, "username", None),
            "status": "complete",
            "patient_interpretation": {
                "state": "screening_finding" if positive else "no_pattern_detected",
                "main_finding": (
                    "Cardiovascular screening finding noted"
                    if positive
                    else "This check did not flag a cardiovascular screening pattern"
                ),
                "what_it_means": (
                    "Based on this saved screening record, a pattern was flagged for clinical follow-up. It is not a medical diagnosis."
                    if positive
                    else "This saved screening record did not trigger a cardiovascular flag. It cannot rule out heart disease."
                ),
                "what_to_do_next": [
                    "Share this summary and your blood pressure or health readings with a doctor.",
                    "Seek prompt medical care for chest discomfort, shortness of breath, or dizziness.",
                ],
                "important_note": None,
            },
            "inputs": (
                {"Recorded summary": str(log.get("input_summary"))}
                if _clean_text(log.get("input_summary"))
                else {}
            ),
        }
        return self.generate_assessment_report(assessment)

    def generate_brain_report(self, user: User, log: Dict[str, Any]) -> BytesIO:
        """Generate a patient-friendly summary PDF for a legacy brain MRI log."""
        predicted = str(log.get("prediction_result") or "").strip().lower()
        assessment = {
            "id": str(log.get("id") or ""),
            "module": "brain",
            "created_at": log.get("created_at"),
            "patient_name": getattr(user, "username", None),
            "status": "complete",
            "result": {"predicted_class": predicted},
        }
        return self.generate_assessment_report(assessment)


report_service = ReportService()
