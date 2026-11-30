from __future__ import annotations

from datetime import datetime
from io import BytesIO
import math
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
_LAVENDER = colors.HexColor("#959EC9")
_TEXT_MUTED = colors.HexColor("#59647B")
_BORDER = colors.HexColor("#D1D8E3")
_BORDER_STRONG = colors.HexColor("#B9C2D3")
_SURFACE = colors.HexColor("#FFFFFF")
_SURFACE_RAISED = colors.HexColor("#F8FAFC")
_SURFACE_SUBTLE = colors.HexColor("#EDF2F4")
_ACCENT_SOFT = colors.HexColor("#FCE8EC")
_ACCENT_BORDER = colors.HexColor("#F2B8C3")
_ACCENT_TEXT = colors.HexColor("#A1021F")
_INDIGO_SOFT = colors.HexColor("#E6E8F5")
_INDIGO_BORDER = colors.HexColor("#C2C8E4")
_VIEWER_BG = colors.HexColor("#101118")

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
    "al",
)

_DIABETES_HIDDEN_EXPLANATION_FIELDS = {"age", "sex", "education", "income"}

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


def _finite_number(value: Any) -> float | None:
    if value is None or value == "":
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
        "\u202f": " ",
        "\u00a0": " ",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("cp1252", "replace").decode("cp1252")


def _xml_text(value: Any) -> str:
    return escape(_pdf_text(value))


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
        self.drawString(left, 9.2 * mm, "MDDS 2.0")
        page_label = f"Page {page_number} of {total_pages}"
        footer_right = f"ID {self._short_id}  |  {page_label}" if self._short_id else page_label
        self.drawRightString(right, 9.2 * mm, footer_right)

        self.restoreState()


class _ScoreScaleFlowable(Flowable):
    """Tasteful 0..1 operating-threshold bar for uncalibrated tabular scores."""

    def __init__(self, score: float, threshold: float | None, positive: bool, width: float) -> None:
        super().__init__()
        self.score = min(1.0, max(0.0, float(score)))
        self.threshold = float(threshold) if threshold is not None and 0.0 <= float(threshold) <= 1.0 else None
        self.positive = positive
        self.width = width
        self.height = 36

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = min(self.width, availWidth)
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        pad_x = 4
        track_w = max(80.0, self.width - 2 * pad_x)
        track_y = 14.0
        track_h = 7.0

        c.setFillColor(_SURFACE_SUBTLE)
        c.setStrokeColor(_BORDER)
        c.setLineWidth(0.6)
        c.roundRect(pad_x, track_y, track_w, track_h, 3.5, stroke=1, fill=1)

        fill_w = max(3.0, self.score * track_w) if self.score > 0 else 0.0
        if fill_w > 0:
            c.setFillColor(_ACCENT_BORDER if self.positive else _INDIGO_BORDER)
            c.roundRect(pad_x, track_y, fill_w, track_h, 3.5, stroke=0, fill=1)

        if self.threshold is not None:
            tx = pad_x + self.threshold * track_w
            c.setStrokeColor(_DEEP_RED)
            c.setLineWidth(1.4)
            c.line(tx, track_y - 3.5, tx, track_y + track_h + 3.5)

            c.setFillColor(_ACCENT_TEXT)
            c.setFont("Helvetica-Bold", 7.5)
            label = f"Operating threshold {self.threshold:.3f}"
            label_x = max(pad_x + 48, min(pad_x + track_w - 48, tx))
            c.drawCentredString(label_x, track_y + track_h + 6.5, label)

        sx = pad_x + self.score * track_w
        c.setFillColor(_MIDNIGHT)
        c.setStrokeColor(_SURFACE)
        c.setLineWidth(1.1)
        c.circle(sx, track_y + track_h / 2.0, 4.6, stroke=1, fill=1)

        c.setFillColor(_TEXT_MUTED)
        c.setFont("Helvetica", 7.5)
        c.drawString(pad_x, 2.5, "0.00")
        c.drawRightString(pad_x + track_w, 2.5, "1.00")
        c.restoreState()


class _ShapChartFlowable(Flowable):
    """Vector diverging horizontal bar chart for up to 5 true CatBoost SHAP features."""

    def __init__(self, rows: list[dict[str, Any]], module: str, width: float) -> None:
        super().__init__()
        self.rows = rows[:5]
        self.module = module
        self.width = width
        self.row_h = 24.0
        self.top_legend_h = 18.0
        self.bottom_caption_h = 16.0
        self.height = self.top_legend_h + len(self.rows) * self.row_h + self.bottom_caption_h

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = min(self.width, availWidth)
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()

        ly = self.height - 11.0
        c.setFillColor(_CRIMSON)
        c.roundRect(0, ly, 8, 6, 1.5, stroke=0, fill=1)
        c.setFillColor(_TEXT_MUTED)
        c.setFont("Helvetica", 7.5)
        c.drawString(12, ly + 0.5, "Pushed score up")

        c.setFillColor(_INDIGO)
        c.roundRect(100, ly, 8, 6, 1.5, stroke=0, fill=1)
        c.setFillColor(_TEXT_MUTED)
        c.drawString(112, ly + 0.5, "Pushed score down")

        max_abs = max((abs(float(item.get("contribution") or 0.0)) for item in self.rows), default=0.0001)
        max_abs = max(max_abs, 0.0001)

        label_w = self.width * 0.45
        bar_area_x = label_w + 6
        bar_area_w = self.width * 0.38
        val_x = self.width

        zero_x = bar_area_x + bar_area_w / 2.0
        half_w = (bar_area_w / 2.0) - 4

        y_cursor = self.height - self.top_legend_h - self.row_h
        for idx, item in enumerate(self.rows):
            name = str(item.get("name") or "")
            raw_label = _FIELD_LABELS.get(name) or item.get("display_name") or name.replace("_", " ").title()
            label_text = _pdf_text(raw_label)
            if len(label_text) > 30:
                label_text = label_text[:28].rstrip() + "..."
            val_str = _format_input_value(self.module, name, item.get("value")) if "value" in item else ""
            if len(val_str) > 30:
                val_str = val_str[:28].rstrip() + "..."

            if idx < len(self.rows) - 1:
                c.setStrokeColor(_SURFACE_SUBTLE)
                c.setLineWidth(0.6)
                c.line(0, y_cursor + 2, self.width, y_cursor + 2)

            c.setFillColor(_MIDNIGHT)
            c.setFont("Helvetica-Bold", 8.2)
            c.drawString(0, y_cursor + 12.5, label_text)
            if val_str:
                c.setFillColor(_TEXT_MUTED)
                c.setFont("Helvetica", 7.3)
                c.drawString(0, y_cursor + 4.0, val_str)

            c.setStrokeColor(_BORDER_STRONG)
            c.setLineWidth(0.75)
            c.line(zero_x, y_cursor + 4.5, zero_x, y_cursor + 19.5)

            contrib = float(item.get("contribution") or 0.0)
            bar_w = (abs(contrib) / max_abs) * half_w
            if abs(contrib) > 0:
                bar_w = max(3.0, bar_w)
            if contrib >= 0:
                c.setFillColor(_CRIMSON)
                if bar_w > 0:
                    c.roundRect(zero_x, y_cursor + 8.0, bar_w, 8.0, min(2.0, bar_w / 2.0), stroke=0, fill=1)
            else:
                c.setFillColor(_INDIGO)
                if bar_w > 0:
                    c.roundRect(zero_x - bar_w, y_cursor + 8.0, bar_w, 8.0, min(2.0, bar_w / 2.0), stroke=0, fill=1)

            digits = 4 if 0 < abs(contrib) < 0.001 else 3
            sign = "+" if contrib >= 0 else "-"
            c.setFillColor(_MIDNIGHT if contrib >= 0 else _INDIGO)
            c.setFont("Helvetica-Bold", 8.2)
            c.drawRightString(val_x, y_cursor + 9.0, f"{sign}{abs(contrib):.{digits}f}")

            y_cursor -= self.row_h

        c.setFillColor(_TEXT_MUTED)
        c.setFont("Helvetica-Oblique", 7.2)
        c.drawString(0, 3.0, "CatBoost SHAP raw-margin contributions relative to model baseline; non-causal.")
        c.restoreState()


class _ClassScoresChartFlowable(Flowable):
    """Vector 4-class raw softmax horizontal bar breakdown for Brain MRI."""

    def __init__(self, class_scores: dict[str, Any], predicted_class: str, width: float) -> None:
        super().__init__()
        items = sorted(
            [(str(k), float(v)) for k, v in class_scores.items() if v is not None],
            key=lambda pair: pair[1],
            reverse=True,
        )
        self.items = items
        self.predicted_class = predicted_class
        self.width = width
        self.row_h = 22.0
        self.height = max(1, len(items)) * self.row_h + 20.0

    def wrap(self, availWidth: float, availHeight: float) -> tuple[float, float]:
        self.width = min(self.width, availWidth)
        return self.width, self.height

    def draw(self) -> None:
        c = self.canv
        c.saveState()
        name_w = self.width * 0.36
        bar_x = name_w + 4
        bar_w = self.width * 0.44
        val_x = self.width

        y_cursor = self.height - self.row_h
        for cls_key, raw_score in self.items:
            score = min(1.0, max(0.0, float(raw_score)))
            is_top = cls_key == self.predicted_class
            label = _pdf_text(_BRAIN_CLASS_LABELS.get(cls_key, cls_key.replace("_", " ").title()))

            c.setFillColor(_MIDNIGHT if is_top else _TEXT_MUTED)
            c.setFont("Helvetica-Bold" if is_top else "Helvetica", 8.5)
            c.drawString(0, y_cursor + 8.0, label)

            c.setFillColor(_SURFACE_SUBTLE)
            c.roundRect(bar_x, y_cursor + 7.0, bar_w, 7.5, 3.5, stroke=0, fill=1)
            fill_w = max(4.0, score * bar_w) if score > 0 else 0.0
            if fill_w > 0:
                c.setFillColor(_DEEP_RED if is_top else _LAVENDER)
                c.roundRect(bar_x, y_cursor + 7.0, fill_w, 7.5, min(3.5, fill_w / 2.0), stroke=0, fill=1)

            c.setFillColor(_MIDNIGHT if is_top else _TEXT_MUTED)
            c.setFont("Helvetica-Bold" if is_top else "Helvetica", 8.5)
            c.drawRightString(val_x, y_cursor + 8.0, f"{score:.3f}")
            y_cursor -= self.row_h

        c.setFillColor(_TEXT_MUTED)
        c.setFont("Helvetica-Oblique", 7.2)
        c.drawString(0, 3.0, "Raw softmax outputs across 4 classes (sum = 1.0); uncalibrated.")
        c.restoreState()


class _MriPanelFlowable(Flowable):
    """Aspect-ratio-preserving matte imaging frame for MRI original, Grad-CAM, or segmentation."""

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
        c.setFont("Helvetica-Bold", 8.8)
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
        c.setFont("Helvetica", 7.3)
        words = self.caption.split()
        lines: list[str] = []
        current: list[str] = []
        max_chars = max(32, int(self.width / 3.9))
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
            cy -= 9.0

        c.restoreState()


class ReportService:
    """Handles creation of PDF reports for legacy logs and modern saved assessments."""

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

    def _probability_to_percent(self, prob: Any) -> str:
        try:
            p = float(prob)
            return f"{p * 100:.1f}%"
        except Exception:
            return str(prob)

    def _heart_risk_explanation(self, risk_label: str) -> str:
        if risk_label == "High":
            return (
                "The legacy model output falls in its HIGH score band. Its output "
                "has not been calibrated as future disease risk and is not a "
                "diagnosis. Discuss concerns with a qualified clinician."
            )
        if risk_label == "Medium":
            return (
                "The legacy model output falls in its MEDIUM score band. It has "
                "not been calibrated as future disease risk. A clinician can "
                "interpret measurements in context."
            )
        return (
            "The legacy model output falls in its LOW score band. This does "
            "not rule out heart disease or replace medical evaluation."
        )

    def _brain_class_explanation(self, predicted_class: str) -> str:
        cls = (predicted_class or "").lower().strip()
        if cls == "no_tumor":
            return (
                "The model did not detect a brain tumor pattern in the MRI image. "
                "However, this is only an AI model output and cannot replace a "
                "radiologist's professional interpretation."
            )
        if cls == "glioma":
            return (
                "The model pattern is most consistent with a glioma-type tumor. "
                "This does NOT confirm a diagnosis. A radiologist and "
                "neurospecialist must review the MRI and perform full clinical evaluation."
            )
        if cls == "meningioma":
            return (
                "The model pattern is most consistent with a meningioma-type tumor. "
                "This is only an AI pattern suggestion and not a diagnosis. "
                "A specialist must confirm any findings."
            )
        if cls == "pituitary":
            return (
                "The model pattern is most consistent with a pituitary-region tumor. "
                "This is not a confirmed diagnosis. A radiologist and doctor must "
                "interpret the MRI and clinical picture."
            )
        return (
            "The model could not clearly map the MRI to one of the expected "
            "classes, or the class name is unknown. Only a qualified doctor "
            "and radiologist can interpret the scan reliably."
        )

    def _medical_disclaimer(self) -> str:
        return (
            "This report is generated by an AI-based educational system. All "
            "results are approximate and can be wrong. This is NOT a medical "
            "diagnosis, prescription, or a substitute for professional medical "
            "advice. Always consult a qualified doctor or healthcare provider "
            "for any decisions about your health."
        )

    def _create_canvas(self) -> canvas.Canvas:
        buffer = BytesIO()
        c = canvas.Canvas(buffer, pagesize=A4)
        c._buffer = buffer  # type: ignore[attr-defined]
        return c

    def _finish_canvas(self, c: canvas.Canvas) -> BytesIO:
        c.showPage()
        c.save()
        buffer: BytesIO = c._buffer  # type: ignore[assignment]
        buffer.seek(0)
        return buffer

    def generate_heart_report(self, user: User, log: Dict[str, Any]) -> BytesIO:
        c = self._create_canvas()
        _, height = A4
        margin_left = 20 * mm
        margin_top = height - 20 * mm

        c.setFont("Helvetica-Bold", 18)
        c.drawString(margin_left, margin_top, "Heart Disease Model Report")
        c.setFont("Helvetica", 10)
        c.drawString(margin_left, margin_top - 14, "Multi Disease Detection System - Educational AI output")

        y = margin_top - 40
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin_left, y, "Patient information")
        c.setFont("Helvetica", 10)
        y -= 14
        c.drawString(margin_left, y, _pdf_text(f"Name: {user.username}"))
        y -= 14
        c.drawString(margin_left, y, _pdf_text(f"Email: {user.email or 'N/A'}"))
        y -= 14
        c.drawString(
            margin_left,
            y,
            _pdf_text(f"Report generated from log ID: {log.get('id')} on {self._format_datetime(log.get('created_at'))}"),
        )

        y -= 26
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin_left, y, "Model result")
        risk_label = str(log.get("prediction_result", "Unknown"))
        probability_str = self._probability_to_percent(log.get("probability"))
        input_summary = str(log.get("input_summary", ""))
        c.setFont("Helvetica", 10)
        y -= 14
        c.drawString(margin_left, y, _pdf_text(f"Model score band (not calibrated): {risk_label}"))
        y -= 14
        c.drawString(margin_left, y, _pdf_text(f"Uncalibrated model probability: {probability_str}"))
        y -= 14
        c.drawString(margin_left, y, "Model type: Heart disease (Random Forest)")

        y -= 20
        c.setFont("Helvetica-Bold", 11)
        c.drawString(margin_left, y, "Input summary")
        y -= 14
        c.setFont("Helvetica", 10)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, y)
        text_obj.setLeading(13)
        for line in input_summary.split(","):
            text_obj.textLine(_pdf_text(line.strip()))
        c.drawText(text_obj)

        y = text_obj.getY() - 20
        c.setFont("Helvetica-Bold", 11)
        c.drawString(margin_left, y, "Interpretation (educational only)")
        y -= 14
        c.setFont("Helvetica", 10)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, y)
        text_obj.setLeading(13)
        for line in self._wrap_text(self._heart_risk_explanation(risk_label), max_chars=90):
            text_obj.textLine(_pdf_text(line))
        c.drawText(text_obj)

        c.setFont("Helvetica", 9)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, 25 * mm)
        text_obj.setLeading(11)
        for line in self._wrap_text(self._medical_disclaimer(), max_chars=95):
            text_obj.textLine(_pdf_text(line))
        c.drawText(text_obj)
        return self._finish_canvas(c)

    def generate_brain_report(self, user: User, log: Dict[str, Any]) -> BytesIO:
        c = self._create_canvas()
        _, height = A4
        margin_left = 20 * mm
        margin_top = height - 20 * mm

        c.setFont("Helvetica-Bold", 18)
        c.drawString(margin_left, margin_top, "Brain MRI AI Analysis Report")
        c.setFont("Helvetica", 10)
        c.drawString(margin_left, margin_top - 14, "Multi Disease Detection System - Educational AI output")

        y = margin_top - 40
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin_left, y, "Patient information")
        c.setFont("Helvetica", 10)
        y -= 14
        c.drawString(margin_left, y, _pdf_text(f"Name: {user.username}"))
        y -= 14
        c.drawString(margin_left, y, _pdf_text(f"Email: {user.email or 'N/A'}"))
        y -= 14
        c.drawString(
            margin_left,
            y,
            _pdf_text(f"Report generated from log ID: {log.get('id')} on {self._format_datetime(log.get('created_at'))}"),
        )

        y -= 26
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin_left, y, "Model result")
        predicted_class = str(log.get("prediction_result", "Unknown"))
        probability_str = self._probability_to_percent(log.get("probability"))
        c.setFont("Helvetica", 10)
        y -= 14
        c.drawString(margin_left, y, _pdf_text(f"Predicted class: {predicted_class}"))
        y -= 14
        c.drawString(margin_left, y, _pdf_text(f"Model probability: {probability_str}"))
        y -= 14
        c.drawString(margin_left, y, "Model type: Brain tumor CNN (4-class: glioma, meningioma, pituitary, no_tumor)")

        y -= 20
        c.setFont("Helvetica-Bold", 11)
        c.drawString(margin_left, y, "Interpretation (educational only)")
        y -= 14
        c.setFont("Helvetica", 10)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, y)
        text_obj.setLeading(13)
        for line in self._wrap_text(self._brain_class_explanation(predicted_class), max_chars=90):
            text_obj.textLine(_pdf_text(line))
        c.drawText(text_obj)

        c.setFont("Helvetica", 9)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, 25 * mm)
        text_obj.setLeading(11)
        for line in self._wrap_text(self._medical_disclaimer(), max_chars=95):
            text_obj.textLine(_pdf_text(line))
        c.drawText(text_obj)
        return self._finish_canvas(c)

    @staticmethod
    def _styles() -> dict[str, ParagraphStyle]:
        return {
            "eyebrow": ParagraphStyle(
                "MddsEyebrow",
                fontName="Helvetica-Bold",
                fontSize=8,
                leading=10.5,
                textColor=_DEEP_RED,
                spaceAfter=2,
            ),
            "title": ParagraphStyle(
                "MddsTitle",
                fontName="Helvetica-Bold",
                fontSize=19,
                leading=23,
                textColor=_MIDNIGHT,
                spaceAfter=2,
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
                leading=19,
                textColor=_MIDNIGHT,
                spaceAfter=4,
            ),
            "score_big": ParagraphStyle(
                "MddsScoreBig",
                fontName="Helvetica-Bold",
                fontSize=23,
                leading=27,
                textColor=_MIDNIGHT,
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
                fontSize=9.5,
                leading=13.5,
                textColor=_MIDNIGHT,
            ),
            "muted": ParagraphStyle(
                "MddsMuted",
                fontName="Helvetica",
                fontSize=8.8,
                leading=12,
                textColor=_TEXT_MUTED,
            ),
            "kv_label": ParagraphStyle(
                "MddsKvLabel",
                fontName="Helvetica",
                fontSize=9,
                leading=11.5,
                textColor=_TEXT_MUTED,
            ),
            "kv_val": ParagraphStyle(
                "MddsKvVal",
                fontName="Helvetica-Bold",
                fontSize=9,
                leading=11.5,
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
    def _finding_summary(module: str, assessment: Dict[str, Any]) -> tuple[str, str, bool]:
        status = str(assessment.get("status") or "complete").lower()
        result = assessment.get("result") or {}
        classification = str(result.get("classification") or "")
        is_failed = status == "failed" or classification == "failed"
        is_indeterminate = not is_failed and (
            status == "indeterminate"
            or classification == "indeterminate"
        )
        if is_failed:
            return (
                "Assessment could not be completed",
                str(result.get("reason") or "No screening score was produced for this run."),
                False,
            )
        if is_indeterminate:
            return (
                "Indeterminate - output withheld",
                str(result.get("reason") or "This output did not meet reliability requirements for scoring."),
                False,
            )
        if module == "brain":
            predicted = str(result.get("predicted_class") or "")
            score = _unit_score(result.get("model_score"))
            has_invalid_score = result.get("model_score") is not None and score is None
            has_invalid_class_scores = result.get("class_scores") is not None and _validated_brain_scores(result) is None
            if predicted not in _BRAIN_CLASS_LABELS or has_invalid_score or has_invalid_class_scores:
                return (
                    "Indeterminate - output withheld",
                    "The stored class or score fields did not pass output consistency checks.",
                    False,
                )
            if predicted == "no_tumor":
                heading = "No tumor pattern predicted"
            else:
                heading = f"{_BRAIN_CLASS_LABELS[predicted]} pattern predicted"
            scope = (
                "Classifier score across four BRISC-style 2D MRI patterns only. "
                "Raw softmax outputs are uncalibrated and do not rule out other findings."
            )
            return heading, scope, predicted != "no_tumor"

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
            return (
                "Indeterminate - output withheld",
                "The stored class, score, or threshold fields did not pass output consistency checks.",
                False,
            )

        headings = {
            "cardiovascular": (
                "Cardiovascular disease label predicted" if positive else "No cardiovascular disease label predicted",
                "Screens for the cross-sectional cardiovascular disease label in training data; not a calibrated 5- or 10-year risk score.",
            ),
            "diabetes": (
                "Diabetes/prediabetes survey label predicted" if positive else "No diabetes/prediabetes survey label predicted",
                "Reflects a cross-sectional self-reported survey screening pattern; not a blood glucose/HbA1c test or confirmed diagnosis.",
            ),
            "kidney": (
                "CKD dataset label predicted" if positive else "No CKD dataset label predicted",
                "Screens for the UCI CKD dataset indicator without staging CKD, estimating eGFR, or establishing severity.",
            ),
        }
        heading, scope = headings.get(
            module,
            ("Screening signal detected" if positive else "No screening signal detected", "Model screening output derived from supplied inputs."),
        )
        return heading, scope, positive

    def _build_card(self, content_flowables: list[Any], width: float, bg=_SURFACE, border=_BORDER, pad_v: float = 10, pad_h: float = 12) -> Table:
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

    def _build_brain_story(
        self,
        assessment: Dict[str, Any],
        asset_paths: Dict[str, Any],
        usable_width: float,
        styles: dict[str, ParagraphStyle],
    ) -> list[Any]:
        story: list[Any] = []
        result = assessment.get("result") or {}
        predicted_class = str(result.get("predicted_class") or "")
        heading, scope, is_pattern = self._finding_summary("brain", assessment)
        score = result.get("model_score")
        is_failed = str(assessment.get("status") or "").lower() == "failed" or result.get("classification") == "failed"
        output_withheld = heading.startswith("Indeterminate")
        has_score = not is_failed and not output_withheld and _unit_score(score) is not None

        finding_bg = _INDIGO_SOFT if is_pattern else _SURFACE_RAISED
        finding_border = _INDIGO_BORDER if is_pattern else _BORDER
        finding_inner: list[Any] = [
            Paragraph("MODEL FINDING", styles["eyebrow"]),
            Paragraph(_xml_text(heading), styles["finding"]),
        ]
        if has_score:
            finding_inner.append(
                Paragraph(
                    f"<b>{float(score):.3f}</b>  <font size='8.5' color='#59647B'>Predicted class score (uncalibrated softmax)</font>",
                    styles["score_big"],
                )
            )
            finding_inner.append(Spacer(1, 3))
        finding_inner.append(Paragraph(_xml_text(scope), styles["body"]))
        story.append(KeepTogether([self._build_card(finding_inner, usable_width, bg=finding_bg, border=finding_border, pad_v=10, pad_h=12)]))
        story.append(Spacer(1, 10))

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
                    f"Submitted slice as analyzed{dim_label}; unannotated.",
                    col_w - 16,
                    frame_height=138,
                )
            ]
        else:
            left_panel = [
                Paragraph("Original 2D MRI slice", styles["section_head"]),
                Paragraph("Original image asset is not attached to this report.", styles["muted"]),
            ]

        class_scores = _validated_brain_scores(result)
        if class_scores:
            right_panel: list[Any] = [
                Paragraph("CLASS SCORE BREAKDOWN", styles["eyebrow"]),
                Paragraph("Four-class softmax outputs", styles["section_head"]),
                Spacer(1, 4),
                _ClassScoresChartFlowable(class_scores, predicted_class, col_w - 20),
            ]
        else:
            right_panel = [
                Paragraph("CLASS SCORE BREAKDOWN", styles["eyebrow"]),
                Paragraph("Class score distribution is unavailable for this assessment.", styles["muted"]),
            ]

        row1 = Table(
            [[left_panel, "", right_panel]],
            colWidths=[col_w, gap, col_w],
        )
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
                ("LEFTPADDING", (2, 0), (2, 0), 10),
                ("RIGHTPADDING", (2, 0), (2, 0), 10),
                ("TOPPADDING", (2, 0), (2, 0), 10),
                ("BOTTOMPADDING", (2, 0), (2, 0), 10),
                ("LEFTPADDING", (1, 0), (1, 0), 0),
                ("RIGHTPADDING", (1, 0), (1, 0), 0),
                ("TOPPADDING", (1, 0), (1, 0), 0),
                ("BOTTOMPADDING", (1, 0), (1, 0), 0),
            ])
        )
        story.append(KeepTogether([row1]))
        story.append(Spacer(1, 10))

        explanation = assessment.get("explanation") or {}
        cam_status = str(explanation.get("status") or "").lower()
        cam_path = asset_paths.get("gradcam_overlay") or asset_paths.get("gradcam")
        if cam_status == "available" and cam_path:
            cam_panel: list[Any] = [
                _MriPanelFlowable(
                    str(cam_path),
                    "Grad-CAM classifier attention",
                    "Regions influencing the EfficientNet-B2 classifier; not a tumor boundary.",
                    col_w - 16,
                    frame_height=134,
                )
            ]
        else:
            cam_panel = [
                Paragraph("EXPLAINABILITY", styles["eyebrow"]),
                Paragraph("Grad-CAM classifier attention", styles["section_head"]),
                Paragraph("Grad-CAM attention visualization is unavailable for this assessment.", styles["muted"]),
            ]

        seg = assessment.get("segmentation") or result.get("segmentation") or {}
        seg_status = str(seg.get("status") or "").lower()
        seg_pixels = seg.get("mask_pixel_count")
        seg_thresh = seg.get("threshold")
        seg_frac = seg.get("image_pixel_fraction")
        seg_path = asset_paths.get("segmentation_overlay") or asset_paths.get("mask")
        valid_threshold = _unit_score(seg_thresh)
        thresh_txt = f"{valid_threshold:.2f}" if valid_threshold is not None else "configured threshold"

        if predicted_class == "no_tumor" or seg_status == "not_run_no_tumor_class":
            seg_panel: list[Any] = [
                Paragraph("SEGMENTATION POLICY", styles["eyebrow"]),
                Paragraph("Segmentation not run", styles["section_head"]),
                Paragraph("Not run for a no-tumor class prediction.", styles["body"]),
            ]
        elif seg_status == "empty_mask" or (seg_pixels is not None and int(seg_pixels) == 0):
            seg_panel = [
                Paragraph("SEGMENTATION OUTPUT", styles["eyebrow"]),
                Paragraph("Empty mask (no region highlighted)", styles["section_head"]),
                Paragraph(
                    f"U-Net ran at threshold {thresh_txt}, and 0 pixels (0.0%) exceeded the threshold. No tumor region was highlighted.",
                    styles["body"],
                ),
            ]
        elif seg_status == "available" and seg_path and (seg_pixels is None or int(seg_pixels) > 0):
            area_note = f" ({float(seg_frac) * 100:.1f}% of image pixels)" if seg_frac is not None else ""
            seg_panel = [
                _MriPanelFlowable(
                    str(seg_path),
                    "U-Net segmentation overlay",
                    f"Threshold {thresh_txt}{area_note} - research mask only, not tumor size.",
                    col_w - 16,
                    frame_height=134,
                )
            ]
        else:
            seg_panel = [
                Paragraph("SEGMENTATION OUTPUT", styles["eyebrow"]),
                Paragraph("Segmentation unavailable", styles["section_head"]),
                Paragraph("The U-Net segmentation overlay is unavailable for this assessment.", styles["muted"]),
            ]

        row2 = Table(
            [[cam_panel, "", seg_panel]],
            colWidths=[col_w, gap, col_w],
        )
        row2.setStyle(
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
        story.append(KeepTogether([row2]))
        return story

    def _build_tabular_story(
        self,
        module: str,
        assessment: Dict[str, Any],
        usable_width: float,
        styles: dict[str, ParagraphStyle],
    ) -> list[Any]:
        story: list[Any] = []
        status = str(assessment.get("status") or "complete").lower()
        result = assessment.get("result") or {}
        classification = str(result.get("classification") or "")
        is_failed = status == "failed" or classification == "failed"
        heading, scope, positive = self._finding_summary(module, assessment)
        is_indeterminate = not is_failed and heading.startswith("Indeterminate")

        score_val = result.get("model_score")
        score_num = _unit_score(score_val)
        has_score = not is_failed and not is_indeterminate and score_num is not None
        threshold_raw = result.get("decision_threshold")
        threshold = _unit_score(threshold_raw)

        finding_bg = _ACCENT_SOFT if positive else _SURFACE_RAISED
        finding_border = _ACCENT_BORDER if positive else _BORDER
        finding_inner: list[Any] = [
            Paragraph("MODEL FINDING", styles["eyebrow"]),
            Paragraph(_xml_text(heading), styles["finding"]),
        ]
        if has_score:
            score_badge = "Model score (calibrated)" if result.get("calibrated") else "Model score (uncalibrated)"
            thresh_note = f"  |  Operating threshold: {threshold:.3f}" if threshold is not None else ""
            finding_inner.append(
                Paragraph(
                    f"<b>{score_num:.3f}</b>  <font size='8.5' color='#59647B'>{_xml_text(score_badge)}{_xml_text(thresh_note)}</font>",
                    styles["score_big"],
                )
            )
            finding_inner.append(Spacer(1, 2))
            finding_inner.append(_ScoreScaleFlowable(score_num, threshold, positive, usable_width - 28))
            finding_inner.append(Spacer(1, 3))
        else:
            finding_inner.append(
                Paragraph("<b>No score produced.</b> Model threshold scoring did not run for this record.", styles["body"])
            )
            finding_inner.append(Spacer(1, 3))

        finding_inner.append(Paragraph(_xml_text(scope), styles["body"]))
        story.append(KeepTogether([self._build_card(finding_inner, usable_width, bg=finding_bg, border=finding_border, pad_v=10, pad_h=12)]))
        story.append(Spacer(1, 10))

        explanation = assessment.get("explanation") or {}
        raw_features = explanation.get("features", []) if isinstance(explanation, dict) else []
        shap_rows = sorted(
            [
                row
                for row in raw_features
                if isinstance(row, dict) and _finite_number(row.get("contribution")) is not None
                and not (
                    module == "diabetes"
                    and str(row.get("name") or "").strip().lower() in _DIABETES_HIDDEN_EXPLANATION_FIELDS
                )
            ],
            key=lambda item: abs(float(item["contribution"])),
            reverse=True,
        )[:5]

        shap_inner: list[Any] = [
            Paragraph("LOCAL MODEL EXPLANATION (SHAP)", styles["eyebrow"]),
            Paragraph("What moved the model score", styles["section_head"]),
        ]
        if shap_rows and not is_failed and not is_indeterminate:
            shap_inner.append(Spacer(1, 2))
            shap_inner.append(_ShapChartFlowable(shap_rows, module, usable_width - 24))
        else:
            shap_inner.append(
                Paragraph("Feature contributions were not generated for this output.", styles["muted"])
            )
        story.append(KeepTogether([self._build_card(shap_inner, usable_width, pad_v=9, pad_h=12)]))
        story.append(Spacer(1, 10))

        input_rows, _ = self._relevant_inputs(module, assessment)
        inputs_inner: list[Any] = [
            Paragraph("KEY INPUTS", styles["eyebrow"]),
            Paragraph(
                "Key inputs",
                styles["section_head"],
            ),
        ]
        if input_rows:
            inputs_inner.append(self._build_kv_grid(input_rows, usable_width - 24, styles))
        else:
            inputs_inner.append(Paragraph("No individual input values were stored for this assessment.", styles["muted"]))
        story.append(KeepTogether([self._build_card(inputs_inner, usable_width, pad_v=9, pad_h=12)]))
        return story

    def generate_assessment_report(
        self,
        assessment: Dict[str, Any],
        asset_paths: Dict[str, Any] | None = None,
    ) -> BytesIO:
        """Create a factual, layout-structured MDDS 2.0 PDF report from a stored assessment."""
        asset_paths = asset_paths or {}
        module = str(assessment.get("module") or "")
        module_titles = {
            "cardiovascular": "Cardiovascular Screening Report",
            "diabetes": "Diabetes & Prediabetes Screening Report",
            "kidney": "Chronic Kidney Disease Screening Report",
            "brain": "Brain MRI Model Assessment Report",
        }
        title = module_titles.get(module, "MDDS 2.0 Assessment Report")
        short_titles = {
            "cardiovascular": "Cardiovascular screening",
            "diabetes": "Diabetes screening",
            "kidney": "Kidney screening",
            "brain": "Brain MRI",
        }
        created_text = self._format_datetime(assessment.get("created_at"))
        raw_id = str(assessment.get("id") or "")
        short_id = (raw_id[:8] if len(raw_id) > 8 else raw_id).rstrip("-")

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

        status_label = str(assessment.get("status") or "complete").replace("_", " ").title()
        header_table = Table(
            [[
                [
                    Paragraph(_xml_text(title), styles["title"]),
                    Paragraph(
                        _xml_text(f"Recorded {created_text}  |  Status: {status_label}"),
                        styles["subtitle"],
                    ),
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

        if module == "brain":
            story.extend(self._build_brain_story(assessment, asset_paths, usable_width, styles))
        else:
            story.extend(self._build_tabular_story(module, assessment, usable_width, styles))

        story.append(Spacer(1, 10))
        result = assessment.get("result") or {}
        raw_steps = result.get("next_steps") or assessment.get("next_steps") or []
        if not isinstance(raw_steps, (list, tuple)):
            raw_steps = []
        next_step = next((str(step).strip() for step in raw_steps if isinstance(step, str) and step.strip()), "")
        if not next_step:
            next_step = (
                "Have the MRI interpreted by a qualified radiologist."
                if module == "brain"
                else "Discuss this output with a qualified healthcare professional."
            )

        notes_inner: list[Any] = [
            Paragraph("NEXT STEP", styles["eyebrow"]),
            Paragraph(_xml_text(next_step), styles["body"]),
        ]
        story.append(KeepTogether([self._build_card(notes_inner, usable_width, bg=_SURFACE_RAISED, border=_BORDER, pad_v=8, pad_h=12)]))

        def _make_canvas(*args, **kwargs):
            return _MddsNumberedCanvas(
                *args,
                header_title=short_titles.get(module, "Assessment report"),
                meta_text=created_text,
                short_id=short_id,
                **kwargs,
            )

        doc.build(story, canvasmaker=_make_canvas)
        buffer.seek(0)
        return buffer

    def _wrap_text(self, text: str, max_chars: int = 90) -> list[str]:
        words = text.split()
        lines: list[str] = []
        current_line: list[str] = []
        for w in words:
            test_line = " ".join(current_line + [w])
            if len(test_line) <= max_chars:
                current_line.append(w)
            else:
                lines.append(" ".join(current_line))
                current_line = [w]
        if current_line:
            lines.append(" ".join(current_line))
        return lines


report_service = ReportService()
