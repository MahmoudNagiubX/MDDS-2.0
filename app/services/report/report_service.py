from __future__ import annotations
from typing import Optional, Dict, Any
from io import BytesIO
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from app.core.managers.database_manager import db_manager
from app.models.user.user import User


class ReportService:
    """
    Handles creation of PDF reports for predictions.
    - Fetches prediction_log rows for a given user
    - Generates PDF reports for heart disease predictions
    - Generates PDF reports for brain tumor predictions
    """
    
    def _row_to_log_dict(self, row) -> Dict[str, Any]:
        """
        Convert a DB row into a plain dict.
        Expected columns:
            id, user_id, model_type, input_summary,
            prediction_result, probability, created_at
        """
        if hasattr(row, "keys"):
            # sqlite3.Row or dict-like
            return dict(row)

        # tuple fallback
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
        """
        Fetch a prediction_logs row by id + user_id,
        optionally filtered by model_type.
        """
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
        if row is None:
            return None

        return self._row_to_log_dict(row)

    # ------------------------------------------------------------------
    # Helpers for formatting
    # ------------------------------------------------------------------
    def _format_datetime(self, value: Any) -> str:
        """
        Try to format ISO datetime string nicely as 'YYYY-MM-DD HH:MM'.
        """
        if not value:
            return "N/A"
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M")
        try:
            dt = datetime.fromisoformat(str(value))
            return dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            return str(value)

    def _probability_to_percent(self, prob: Any) -> str:
        """
        Convert stored probability to '87%' style string.
        """
        try:
            p = float(prob)
            return f"{p * 100:.1f}%"
        except Exception:
            return str(prob)

    def _heart_risk_explanation(self, risk_label: str) -> str:
        """
        A short text similar to PredictionService._generate_heart_suggestion,
        but tailored for the PDF report.
        """
        if risk_label == "High":
            return (
                "The legacy model output falls in its HIGH score band. Its output "
                "has not been calibrated as future disease risk and is not a "
                "diagnosis. Discuss concerns with a qualified clinician."
            )
        elif risk_label == "Medium":
            return (
                "The legacy model output falls in its MEDIUM score band. It has "
                "not been calibrated as future disease risk. A clinician can "
                "interpret measurements in context."
            )
        else:
            return (
                "The legacy model output falls in its LOW score band. This does "
                "not rule out heart disease or replace medical evaluation."
            )

    def _brain_class_explanation(self, predicted_class: str) -> str:
        """
        Provide a simple textual explanation for a brain tumor class.
        """
        cls = (predicted_class or "").lower().strip()
        if cls == "no_tumor":
            return (
                "The model did not detect a brain tumor pattern in the MRI image. "
                "However, this is only an AI model output and cannot replace a "
                "radiologist's professional interpretation."
            )
        elif cls == "glioma":
            return (
                "The model pattern is most consistent with a glioma-type tumor. "
                "This does NOT confirm a diagnosis. A radiologist and "
                "neurospecialist must review the MRI and perform full clinical "
                "evaluation."
            )
        elif cls == "meningioma":
            return (
                "The model pattern is most consistent with a meningioma-type tumor. "
                "This is only an AI pattern suggestion and not a diagnosis. "
                "A specialist must confirm any findings."
            )
        elif cls == "pituitary":
            return (
                "The model pattern is most consistent with a pituitary-region tumor. "
                "This is not a confirmed diagnosis. A radiologist and doctor must "
                "interpret the MRI and clinical picture."
            )
        else:
            return (
                "The model could not clearly map the MRI to one of the expected "
                "classes, or the class name is unknown. Only a qualified doctor "
                "and radiologist can interpret the scan reliably."
            )

    def _medical_disclaimer(self) -> str:
        """
        Common disclaimer added to all reports.
        """
        return (
            "This report is generated by an AI-based educational system. All "
            "results are approximate and can be wrong. This is NOT a medical "
            "diagnosis, prescription, or a substitute for professional medical "
            "advice. Always consult a qualified doctor or healthcare provider "
            "for any decisions about your health."
        )

    # ------------------------------------------------------------------
    # PDF generation helpers
    # ------------------------------------------------------------------
    def _create_canvas(self) -> canvas.Canvas:
        """
        Create a ReportLab canvas on a BytesIO buffer and return the canvas.
        The caller is responsible for saving and rewinding the buffer.
        """
        buffer = BytesIO()
        c = canvas.Canvas(buffer, pagesize=A4)
        # Attach buffer to canvas so caller can access it later
        c._buffer = buffer  # type: ignore[attr-defined]
        return c

    def _finish_canvas(self, c: canvas.Canvas) -> BytesIO:
        """
        Finalize the PDF and return the BytesIO buffer.
        """
        c.showPage()
        c.save()
        buffer: BytesIO = c._buffer  # type: ignore[assignment]
        buffer.seek(0)
        return buffer

    # ------------------------------------------------------------------
    # Public API: Generate heart report
    # ------------------------------------------------------------------
    def generate_heart_report(self, user: User, log: Dict[str, Any]) -> BytesIO:
        """
        Create a PDF report for a heart-disease prediction.
        """
        c = self._create_canvas()
        width, height = A4

        # Margins
        margin_left = 20 * mm
        margin_top = height - 20 * mm

        # Title
        c.setFont("Helvetica-Bold", 18)
        c.drawString(margin_left, margin_top, "Heart Disease Model Report")

        # Subtitle
        c.setFont("Helvetica", 10)
        c.drawString(
            margin_left,
            margin_top - 14,
            "Multi Disease Detection System – Educational AI output",
        )

        # Section: Patient info
        y = margin_top - 40
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin_left, y, "Patient information")

        c.setFont("Helvetica", 10)
        y -= 14
        c.drawString(margin_left, y, f"Name: {user.username}")
        y -= 14
        c.drawString(margin_left, y, f"Email: {user.email or 'N/A'}")
        y -= 14
        c.drawString(
            margin_left,
            y,
            f"Report generated from log ID: {log.get('id')} "
            f"on {self._format_datetime(log.get('created_at'))}",
        )

        # Section: Model result
        y -= 26
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin_left, y, "Model result")

        risk_label = str(log.get("prediction_result", "Unknown"))
        probability_str = self._probability_to_percent(log.get("probability"))
        input_summary = str(log.get("input_summary", ""))

        c.setFont("Helvetica", 10)
        y -= 14
        c.drawString(margin_left, y, f"Model score band (not calibrated): {risk_label}")
        y -= 14
        c.drawString(margin_left, y, f"Uncalibrated model probability: {probability_str}")
        y -= 14
        c.drawString(margin_left, y, f"Model type: Heart disease (Random Forest)")

        # Input summary
        y -= 20
        c.setFont("Helvetica-Bold", 11)
        c.drawString(margin_left, y, "Input summary")
        y -= 14
        c.setFont("Helvetica", 10)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, y)
        text_obj.setLeading(13)
        for line in input_summary.split(","):
            text_obj.textLine(line.strip())
        c.drawText(text_obj)

        # Explanation
        y = text_obj.getY() - 20
        c.setFont("Helvetica-Bold", 11)
        c.drawString(margin_left, y, "Interpretation (educational only)")
        y -= 14
        explanation = self._heart_risk_explanation(risk_label)
        c.setFont("Helvetica", 10)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, y)
        text_obj.setLeading(13)
        for line in self._wrap_text(explanation, max_chars=90):
            text_obj.textLine(line)
        c.drawText(text_obj)

        # Disclaimer at bottom
        disclaimer = self._medical_disclaimer()
        c.setFont("Helvetica", 9)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, 25 * mm)
        text_obj.setLeading(11)
        for line in self._wrap_text(disclaimer, max_chars=95):
            text_obj.textLine(line)
        c.drawText(text_obj)

        return self._finish_canvas(c)

    # ------------------------------------------------------------------
    # Public API: Generate brain report
    # ------------------------------------------------------------------
    def generate_brain_report(self, user: User, log: Dict[str, Any]) -> BytesIO:
        """
        Create a PDF report for a brain-tumor prediction (4-class model).
        """
        c = self._create_canvas()
        width, height = A4

        margin_left = 20 * mm
        margin_top = height - 20 * mm

        # Title
        c.setFont("Helvetica-Bold", 18)
        c.drawString(margin_left, margin_top, "Brain MRI AI Analysis Report")

        # Subtitle
        c.setFont("Helvetica", 10)
        c.drawString(
            margin_left,
            margin_top - 14,
            "Multi Disease Detection System – Educational AI output",
        )

        # Patient info
        y = margin_top - 40
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin_left, y, "Patient information")

        c.setFont("Helvetica", 10)
        y -= 14
        c.drawString(margin_left, y, f"Name: {user.username}")
        y -= 14
        c.drawString(margin_left, y, f"Email: {user.email or 'N/A'}")
        y -= 14
        c.drawString(
            margin_left,
            y,
            f"Report generated from log ID: {log.get('id')} "
            f"on {self._format_datetime(log.get('created_at'))}",
        )

        # Model result
        y -= 26
        c.setFont("Helvetica-Bold", 12)
        c.drawString(margin_left, y, "Model result")

        predicted_class = str(log.get("prediction_result", "Unknown"))
        probability_str = self._probability_to_percent(log.get("probability"))

        c.setFont("Helvetica", 10)
        y -= 14
        c.drawString(margin_left, y, f"Predicted class: {predicted_class}")
        y -= 14
        c.drawString(margin_left, y, f"Model probability: {probability_str}")
        y -= 14
        c.drawString(
            margin_left,
            y,
            "Model type: Brain tumor CNN (4-class: glioma, meningioma, pituitary, no_tumor)",
        )

        # Interpretation
        y -= 20
        c.setFont("Helvetica-Bold", 11)
        c.drawString(margin_left, y, "Interpretation (educational only)")
        y -= 14
        explanation = self._brain_class_explanation(predicted_class)
        c.setFont("Helvetica", 10)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, y)
        text_obj.setLeading(13)
        for line in self._wrap_text(explanation, max_chars=90):
            text_obj.textLine(line)
        c.drawText(text_obj)

        # Disclaimer at bottom
        disclaimer = self._medical_disclaimer()
        c.setFont("Helvetica", 9)
        text_obj = c.beginText()
        text_obj.setTextOrigin(margin_left, 25 * mm)
        text_obj.setLeading(11)
        for line in self._wrap_text(disclaimer, max_chars=95):
            text_obj.textLine(line)
        c.drawText(text_obj)

        return self._finish_canvas(c)

    def generate_assessment_report(
        self,
        assessment: Dict[str, Any],
        asset_paths: Dict[str, Any] | None = None,
    ) -> BytesIO:
        """Create a factual report from a stored, owner-checked assessment."""
        asset_paths = asset_paths or {}
        module_titles = {
            "cardiovascular": "Cardiovascular screening",
            "diabetes": "Diabetes and prediabetes screening",
            "kidney": "Chronic kidney disease screening",
            "brain": "Brain MRI model assessment",
        }
        title = module_titles.get(assessment.get("module"), "MDDS 2.0 assessment")
        result = assessment.get("result", {})
        model = assessment.get("model", {})
        c = self._create_canvas()
        _, page_height = A4
        left = 20 * mm
        y = page_height - 22 * mm

        def section(label: str, lines: list[str]) -> None:
            nonlocal y
            if y < 40 * mm:
                c.showPage()
                y = page_height - 22 * mm
            c.setFont("Helvetica-Bold", 12)
            c.drawString(left, y, label)
            y -= 16
            c.setFont("Helvetica", 10)
            for line in lines:
                safe_line = str(line).encode("latin-1", "replace").decode("latin-1")
                for wrapped in self._wrap_text(safe_line, max_chars=94):
                    if y < 30 * mm:
                        c.showPage()
                        y = page_height - 22 * mm
                        c.setFont("Helvetica", 10)
                    c.drawString(left, y, wrapped)
                    y -= 13
            y -= 10

        c.setTitle(f"MDDS 2.0 - {title}")
        c.setFont("Helvetica-Bold", 18)
        c.drawString(left, y, "MDDS 2.0 | Educational assessment report")
        y -= 24
        c.setFont("Helvetica", 12)
        c.drawString(left, y, title)
        y -= 24
        section("Assessment details", [
            f"Assessment ID: {assessment.get('id', 'N/A')}",
            f"Created: {assessment.get('created_at', 'N/A')}",
            f"Model: {model.get('architecture', model.get('id', 'N/A'))}",
            f"Model version: {model.get('version', 'N/A')}",
            f"Completion status: {assessment.get('status', 'N/A')}",
        ])
        detail_lines = []
        for key, value in result.items():
            if isinstance(value, (str, int, float, bool)) or value is None:
                detail_lines.append(f"{key.replace('_', ' ').title()}: {value}")
        section("Stored model output", detail_lines or ["No scalar model output was recorded."])
        input_lines = [f"{key.replace('_', ' ').title()}: {value}" for key, value in assessment.get("inputs", {}).items()]
        section("Input summary", input_lines[:40] or ["No input values were stored."])
        explanation = assessment.get("explanation", {})
        shap_rows = explanation.get("features", []) if isinstance(explanation, dict) else []
        explanation_lines = [
            f"{item.get('display_name', item.get('name'))}: value={item.get('value')}; contribution={item.get('contribution')} ({item.get('direction')})"
            for item in shap_rows[:6]
            if isinstance(item, dict)
        ]
        if explanation.get("kind"):
            explanation_lines.insert(0, f"{explanation.get('kind')}: {explanation.get('meaning', '')}")
        section("Model explanation", explanation_lines or ["No explanation data is available for this assessment."])
        section("General next steps", result.get("next_steps", ["Discuss relevant concerns with a qualified healthcare professional."]))
        section("Limitations", [str(item) for item in assessment.get("limitations", [])] + [self._medical_disclaimer()])

        visual_types = [asset for asset in ("original", "gradcam_overlay", "segmentation_overlay") if asset in asset_paths]
        for asset_type in visual_types:
            try:
                c.showPage()
                c.setFont("Helvetica-Bold", 13)
                c.drawString(left, page_height - 20 * mm, asset_type.replace("_", " ").title())
                available_width = A4[0] - 40 * mm
                available_height = page_height - 50 * mm
                c.drawImage(ImageReader(str(asset_paths[asset_type])), left, 18 * mm, width=available_width, height=available_height, preserveAspectRatio=True, anchor="c", mask="auto")
                c.setFont("Helvetica", 9)
                c.drawString(left, 12 * mm, "Research visualization only; not a diagnosis or ground-truth annotation.")
            except Exception:
                # A missing or unreadable optional image does not invalidate the stored report.
                continue
        return self._finish_canvas(c)

    # ------------------------------------------------------------------
    # Simple text wrapping helper
    # ------------------------------------------------------------------
    def _wrap_text(self, text: str, max_chars: int = 90) -> list[str]:
        """
        Naive word-wrap for long paragraphs for ReportLab.
        """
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


# Singleton instance
report_service = ReportService()
