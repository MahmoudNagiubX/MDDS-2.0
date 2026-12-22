"""Read-only, allowlisted evidence tools used by the medical assistant."""

from __future__ import annotations

import copy
import hashlib
import html
import json
from html.parser import HTMLParser
import logging
import math
import re
import time
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.parse import urlencode, urlparse
import xml.etree.ElementTree as ET

import requests

from app.core.managers.database_manager import db_manager
from app.services.patient_interpretation import patient_interpretation
from app.services.patient_workspace_service import PatientWorkspaceService


logger = logging.getLogger(__name__)

MEDLINEPLUS_URL = "https://wsearch.nlm.nih.gov/ws/query"
DAILYMED_BASE_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
DAILYMED_LABEL_URL = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={}"
_DRUG_MONOGRAPHS = {"ibuprofen": "a682159", "metformin": "a696005"}
MAX_RESPONSE_BYTES = 2_000_000
MAX_SEARCH_RESULTS = 3
MAX_LABEL_CANDIDATES = 3
DIABETES_GENERAL_HEALTH_LABELS = {
    1: "Excellent",
    2: "Very good",
    3: "Good",
    4: "Fair",
    5: "Poor",
}


class _ExternalNotFound(Exception):
    pass


class _ProviderUnavailable(Exception):
    pass


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _plain_text(value: str, limit: int = 1200) -> str:
    parser = _TextExtractor()
    parser.feed(value)
    text = " ".join(" ".join(parser.parts).split())
    return html.unescape(text)[:limit].strip()


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _element_text(element: ET.Element) -> str:
    return " ".join(" ".join(part for part in element.itertext() if part).split())


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_external_query(value: str) -> str:
    """Keep only generic, lowercase medical terms; drop recognizable identifiers."""
    value = (value or "")[:500]
    value = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", " ", value)
    value = re.sub(r"\b(?:my name is|patient name is|email is|phone is|mrn is)\b[^,.;]*", " ", value, flags=re.I)
    value = re.sub(r"\b(?:\+?\d[\d .()/-]{5,}\d)\b", " ", value)
    value = re.sub(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", " ", value, flags=re.I)
    stop_words = {
        "i", "me", "my", "mine", "we", "our", "you", "your", "patient", "person",
        "name", "email", "phone", "mrn", "is", "are", "was", "were", "have", "has",
        "had", "with", "for", "and", "the", "a", "an", "of", "to", "in", "on",
    }
    words = re.findall(r"[A-Za-z-]+", value)
    generic_terms = [word.lower() for word in words if word.islower() and word.lower() not in stop_words]
    return " ".join(generic_terms[:12])[:180]


def _safe_context_value(value: Any) -> str:
    """Keep relevant health text while removing common direct identifiers."""
    text = str(value or "")
    text = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", "[redacted]", text)
    text = re.sub(r"\b(?:my name is|patient name is|email is|phone is|mrn is|medical record number is)\b[^,.;\n]*", "[redacted]", text, flags=re.I)
    text = re.sub(r"\b(?:MRN|medical record(?: number)?|patient ID|account number)\s*[:#-]?\s*[A-Za-z0-9-]{4,}", "[redacted]", text, flags=re.I)
    text = re.sub(r"\b(?:\+?\d[\d .()/-]{7,}\d)\b", "[redacted]", text)
    return " ".join(text.split())[:500]


def _is_safe_medlineplus_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.hostname == "medlineplus.gov" and not parsed.username


def _make_source(source_id: str, title: str, url: str, provider: str, retrieved_at: str) -> dict[str, str]:
    return {
        "id": source_id,
        "title": title[:240],
        "url": url,
        "provider": provider,
        "retrieved_at": retrieved_at,
    }


def _dailymed_search_source(path: str, params: dict[str, Any], title: str) -> dict[str, str]:
    url = f"{DAILYMED_BASE_URL}/{path}?{urlencode(params)}"
    source_id = "dailymed-search-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
    return _make_source(source_id, title, url, "DailyMed", _now_iso())


class MedicalTools:
    """Small, read-only adapters for MedlinePlus, DailyMed, and existing SQLite data."""

    def __init__(
        self,
        db=None,
        http_session=None,
        timeout_seconds: float = 8.0,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self.db = db or db_manager
        self.http = http_session or requests.Session()
        self.timeout_seconds = min(max(float(timeout_seconds), 1.0), 15.0)
        self._sleep = sleeper
        self._medline_cache: dict[str, tuple[float, dict[str, Any]]] = {}

    def _get(self, url: str, params: dict[str, Any] | None = None):
        """Use only fixed HTTPS hosts, bounded response sizes, and one retry."""
        for attempt in range(2):
            try:
                response = self.http.get(
                    url,
                    params=params,
                    timeout=self.timeout_seconds,
                    headers={"Accept": "application/json, application/xml, text/xml", "User-Agent": "MDDS-2.0-medical-assistant"},
                    allow_redirects=False,
                )
                status = int(response.status_code)
                if status == 404:
                    raise _ExternalNotFound
                if status == 429 or status >= 500:
                    if attempt == 0:
                        self._sleep(0.2)
                        continue
                    raise _ProviderUnavailable
                if 300 <= status < 400:
                    raise _ProviderUnavailable
                if status >= 400:
                    raise _ProviderUnavailable
                content = getattr(response, "content", b"")
                if len(content) > MAX_RESPONSE_BYTES:
                    raise _ProviderUnavailable
                return response
            except _ExternalNotFound:
                raise
            except (requests.Timeout, requests.ConnectionError, requests.HTTPError):
                if attempt == 0:
                    self._sleep(0.2)
                    continue
                raise _ProviderUnavailable from None
        raise _ProviderUnavailable

    def search_medical_knowledge(self, search_terms: str) -> dict[str, Any]:
        """Search English MedlinePlus topics with generic terms, never arbitrary URLs."""
        query = _safe_external_query(search_terms)
        if not query:
            return {"status": "no_results", "results": [], "sources": []}
        cached = self._medline_cache.get(query)
        if cached and cached[0] > time.monotonic():
            return copy.deepcopy(cached[1])

        try:
            response = self._get(
                MEDLINEPLUS_URL,
                {"db": "healthTopics", "term": query, "rettype": "brief", "retmax": MAX_SEARCH_RESULTS, "tool": "MDDS20"},
            )
            raw_xml = response.content
            if b"<!DOCTYPE" in raw_xml.upper() or b"<!ENTITY" in raw_xml.upper():
                raise ValueError("DTD and entity declarations are not accepted.")
            root = ET.fromstring(raw_xml)
        except _ExternalNotFound:
            return {"status": "no_results", "results": [], "sources": []}
        except (requests.RequestException, _ProviderUnavailable, ET.ParseError, ValueError, TypeError):
            logger.info("Medical knowledge lookup unavailable; provider response omitted from logs.")
            return {"status": "unavailable", "results": [], "sources": []}

        retrieved_at = _now_iso()
        results: list[dict[str, Any]] = []
        sources: list[dict[str, str]] = []
        for document in (node for node in root.iter() if _local_name(node.tag) == "document"):
            url = document.attrib.get("url", "")
            if not _is_safe_medlineplus_url(url):
                continue
            title = ""
            summary = ""
            for content in (node for node in document if _local_name(node.tag) == "content"):
                name = content.attrib.get("name", "").lower()
                value = _plain_text(_element_text(content), 1400)
                if name == "title" and not title:
                    title = value
                elif name in {"fullsummary", "snippet"} and len(value) > len(summary):
                    summary = value
            if not title:
                continue
            if not summary:
                summary = "The MedlinePlus topic page contains further information."
            source_id = "medlineplus-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
            source = _make_source(source_id, title, url, "MedlinePlus", retrieved_at)
            sources.append(source)
            results.append(
                {
                    "title": title[:240],
                    "summary": summary[:1000],
                    "source_id": source_id,
                }
            )
            if len(results) == MAX_SEARCH_RESULTS:
                break
        if not results:
            result = {"status": "no_results", "results": [], "sources": []}
        else:
            result = {"status": "ok", "retrieved_at": retrieved_at, "results": results, "sources": sources}
        if len(self._medline_cache) >= 64:
            self._medline_cache.pop(next(iter(self._medline_cache)))
        self._medline_cache[query] = (time.monotonic() + 24 * 60 * 60, result)
        return copy.deepcopy(result)

    def get_drug_monograph(self, generic_name: str) -> dict[str, Any] | None:
        """Retrieve the general-use section of a verified MedlinePlus monograph."""
        article = _DRUG_MONOGRAPHS.get(generic_name)
        if article is None:
            return None
        url = f"https://medlineplus.gov/druginfo/meds/{article}.html"
        try:
            response = self._get(url)
            document = response.content.decode("utf-8", errors="replace")
            purpose = re.search(r'<div\b[^>]*\bid="why"[^>]*>(.*?)</section>', document, re.S)
            if purpose is None:
                return None
            section = _plain_text(purpose.group(1), 1700)
            if generic_name not in section.lower():
                return None
        except (requests.RequestException, _ExternalNotFound, _ProviderUnavailable):
            return None
        source_id = f"medlineplus-drug:{article}"
        return {
            "results": [{"summary": section, "source_id": source_id}],
            "sources": [_make_source(source_id, generic_name.title(), url, "MedlinePlus", _now_iso())],
        }

    @staticmethod
    def _clean_drug_name(value: str) -> tuple[str, list[str]] | None:
        value = " ".join((value or "").split())[:120]
        if not value or len(value) < 2 or re.search(r"[@/:\\\n]|\b(?:my|patient|email|phone|mrn|i take|i have)\b", value, re.I):
            return None
        if not re.fullmatch(r"[A-Za-z0-9 .,+()%-]+", value):
            return None
        raw_lower = value.lower()
        qualifiers: list[str] = []
        strength_matches = re.findall(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|%)\b", raw_lower)
        qualifiers.extend(re.sub(r"\s+", "", item) for item in strength_matches)
        qualifiers.extend(dict.fromkeys(re.findall(r"\b(?:er|xr|sr|xl)\b", raw_lower)))
        for term in (
            "extended release", "immediate release", "delayed release", "oral solution",
            "oral suspension", "chewable tablet", "film coated", "tablet", "capsule",
            "injection", "topical cream", "topical",
        ):
            if term in raw_lower:
                qualifiers.append(term)
        base = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|%)\b", " ", raw_lower)
        base = re.sub(r"\b(?:er|xr|sr|xl)\b", " ", base)
        for term in sorted(
            ("extended release", "immediate release", "delayed release", "oral solution", "oral suspension", "chewable tablet", "film coated", "tablet", "capsule", "injection", "topical cream", "topical"),
            key=len,
            reverse=True,
        ):
            base = base.replace(term, " ")
        base = " ".join(re.findall(r"[a-z][a-z-]*", base))
        if not base:
            return None
        return base, list(dict.fromkeys(qualifiers))

    @staticmethod
    def _is_combination_name(name: str) -> bool:
        return bool(re.search(r"\b(?:and|with)\b|,", name, re.I))

    @staticmethod
    def _starts_with_ingredient(title: str, ingredient: str) -> bool:
        """Conservatively exclude combination labels and labeler-first records."""
        title = re.sub(r"\[[^\]]*\]", " ", title).strip()
        pattern = r"^\s*\(*\s*" + r"\s+".join(re.escape(part) for part in ingredient.split()) + r"\b"
        return bool(re.search(pattern, title, re.I))

    @staticmethod
    def _matches_qualifiers(title: str, qualifiers: list[str]) -> bool:
        normalized_title = re.sub(r"[^a-z0-9]", "", title.lower())
        for qualifier in qualifiers:
            if qualifier in {"er", "xr", "sr", "xl"}:
                if not re.search(rf"\b{qualifier}\b", title, re.I):
                    return False
                continue
            normalized_qualifier = re.sub(r"[^a-z0-9]", "", qualifier.lower())
            if normalized_qualifier not in normalized_title:
                return False
        return True

    @staticmethod
    def _has_unrequested_release_form(title: str, qualifiers: list[str]) -> bool:
        release_forms = (
            (r"\b(?:extended\s+release|er|xr|xl)\b", {"extended release", "er", "xr", "xl"}),
            (r"\b(?:immediate\s+release|ir)\b", {"immediate release", "ir"}),
            (r"\b(?:delayed\s+release|dr)\b", {"delayed release", "dr"}),
            (r"\b(?:sustained\s+release|sr)\b", {"sustained release", "sr"}),
        )
        query_terms = {term.lower() for term in qualifiers}
        for pattern, aliases in release_forms:
            if re.search(pattern, title, re.I) and not query_terms.intersection(aliases):
                return True
        return False

    def lookup_medication(self, generic_name: str) -> dict[str, Any]:
        """Return one exact DailyMed label or distinct choices when the query is ambiguous."""
        cleaned = self._clean_drug_name(generic_name)
        if cleaned is None:
            return {"status": "invalid_query", "message": "Provide only a generic drug name and, if needed, its strength or formulation.", "medication_information": None, "candidates": [], "sources": []}
        base_name, qualifiers = cleaned

        try:
            name_response = self._get(
                f"{DAILYMED_BASE_URL}/drugnames.json",
                {"drug_name": base_name, "name_type": "generic", "pagesize": 100, "page": 1},
            )
            name_data = name_response.json()
            records = name_data.get("data", []) if isinstance(name_data, dict) else []
            if not isinstance(records, list):
                raise ValueError("Invalid drug name response.")
            name_metadata = name_data.get("metadata", {}) if isinstance(name_data, dict) else {}
            name_total = int(name_metadata.get("total_elements", len(records))) if isinstance(name_metadata, dict) else len(records)
        except _ExternalNotFound:
            return {"status": "no_results", "medication_information": None, "candidates": [], "sources": []}
        except (requests.RequestException, _ProviderUnavailable, ValueError, TypeError):
            logger.info("Medication name lookup unavailable; provider response omitted from logs.")
            return {"status": "unavailable", "medication_information": None, "candidates": [], "sources": []}

        if name_total > len(records):
            search_source = _dailymed_search_source(
                "drugnames.json",
                {"drug_name": base_name, "name_type": "generic", "pagesize": 100, "page": 1},
                "DailyMed generic drug-name search results (first page)",
            )
            partial_names = [
                str(item.get("drug_name", ""))[:160]
                for item in records[:MAX_LABEL_CANDIDATES]
                if isinstance(item, dict) and item.get("drug_name")
            ]
            return {
                "status": "ambiguous",
                "message": "The medication-name search is paginated; specify a more exact active ingredient before using a product label.",
                "medication_information": None,
                "candidates": [{"title": name, "source_id": search_source["id"]} for name in partial_names],
                "sources": [search_source],
            }

        base_tokens = set(base_name.split())
        canonical_names: list[str] = []
        for record in records:
            if not isinstance(record, dict) or str(record.get("name_type", "")).upper() not in {"G", "GENERIC"}:
                continue
            candidate_name = str(record.get("drug_name", "")).strip()
            candidate_tokens = set(re.findall(r"[a-z]+", candidate_name.lower()))
            if base_tokens.issubset(candidate_tokens) and not self._is_combination_name(candidate_name):
                canonical_names.append(candidate_name)
        canonical_names = list(dict.fromkeys(canonical_names))
        exact_names = [name for name in canonical_names if " ".join(name.lower().split()) == base_name]
        if len(exact_names) == 1:
            canonical_name = exact_names[0]
        elif len(canonical_names) == 1:
            canonical_name = canonical_names[0]
        elif len(canonical_names) > 1:
            choices = canonical_names[:MAX_LABEL_CANDIDATES]
            search_source = _dailymed_search_source(
                "drugnames.json",
                {"drug_name": base_name, "name_type": "generic", "pagesize": 100, "page": 1},
                "DailyMed generic drug-name search results",
            )
            return {
                "status": "ambiguous",
                "message": "Several active ingredients match; specify the exact generic ingredient.",
                "medication_information": None,
                "candidates": [{"title": name, "source_id": search_source["id"]} for name in choices],
                "sources": [search_source],
            }
        else:
            return {"status": "no_results", "medication_information": None, "candidates": [], "sources": []}

        try:
            spl_response = self._get(
                f"{DAILYMED_BASE_URL}/spls.json",
                {"drug_name": canonical_name, "name_type": "generic", "pagesize": 100, "page": 1},
            )
            spl_data = spl_response.json()
            spl_records = spl_data.get("data", []) if isinstance(spl_data, dict) else []
            if not isinstance(spl_records, list):
                raise ValueError("Invalid SPL search response.")
            spl_metadata = spl_data.get("metadata", {}) if isinstance(spl_data, dict) else {}
            spl_total = int(spl_metadata.get("total_elements", len(spl_records))) if isinstance(spl_metadata, dict) else len(spl_records)
        except _ExternalNotFound:
            return {"status": "no_results", "medication_information": None, "candidates": [], "sources": []}
        except (requests.RequestException, _ProviderUnavailable, ValueError, TypeError):
            logger.info("Medication label search unavailable; provider response omitted from logs.")
            return {"status": "unavailable", "medication_information": None, "candidates": [], "sources": []}

        candidates = []
        for item in spl_records:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            set_id = str(item.get("setid", "")).strip().lower()
            if not title or not re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", set_id):
                continue
            if not self._starts_with_ingredient(title, canonical_name):
                continue
            if qualifiers and not self._matches_qualifiers(title, qualifiers):
                continue
            if self._has_unrequested_release_form(title, qualifiers):
                continue
            candidates.append(
                {
                    "title": title[:240],
                    "setid": set_id,
                    "published_date": str(item.get("published_date", ""))[:80],
                }
            )
        if not candidates:
            if spl_records:
                search_source = _dailymed_search_source(
                    "spls.json",
                    {"drug_name": canonical_name, "name_type": "generic", "pagesize": 100, "page": 1},
                    "DailyMed product-label search results (first page)",
                )
                display_candidates = []
                for item in spl_records:
                    if not isinstance(item, dict):
                        continue
                    title = str(item.get("title", "")).strip()
                    set_id = str(item.get("setid", "")).strip().lower()
                    if (
                        title
                        and self._starts_with_ingredient(title, canonical_name)
                        and re.fullmatch(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", set_id)
                    ):
                        display_candidates.append(
                            {
                                "title": title[:240],
                                "setid": set_id,
                                "published_date": str(item.get("published_date", ""))[:80],
                                "source_id": search_source["id"],
                            }
                        )
                return {
                    "status": "ambiguous",
                    "message": "DailyMed did not expose enough product detail in its search listing to verify the requested formulation; no label was selected.",
                    "medication_information": None,
                    "candidates": display_candidates[:MAX_LABEL_CANDIDATES],
                    "sources": [search_source],
                }
            return {"status": "no_results", "medication_information": None, "candidates": [], "sources": []}

        if len(candidates) != 1 or spl_total > len(spl_records):
            search_source = _dailymed_search_source(
                "spls.json",
                {"drug_name": canonical_name, "name_type": "generic", "pagesize": 100, "page": 1},
                "DailyMed product-label search results (first page)",
            )
            selected = candidates[:MAX_LABEL_CANDIDATES]
            return {
                "status": "ambiguous",
                "message": "Multiple or paginated product-specific labels may match. Ask the user to specify the exact formulation and strength before summarizing a label.",
                "medication_information": None,
                "candidates": [
                    {"title": item["title"], "setid": item["setid"], "published_date": item["published_date"], "source_id": search_source["id"]}
                    for item in selected
                ],
                "sources": [search_source],
            }

        selected = candidates[0]
        try:
            label_response = self._get(f"{DAILYMED_BASE_URL}/spls/{selected['setid']}.xml")
            raw_xml = label_response.content
            if b"<!DOCTYPE" in raw_xml.upper() or b"<!ENTITY" in raw_xml.upper():
                raise ValueError("DTD and entity declarations are not accepted.")
            root = ET.fromstring(raw_xml)
        except _ExternalNotFound:
            return {"status": "no_results", "medication_information": None, "candidates": [], "sources": []}
        except (requests.RequestException, _ProviderUnavailable, ET.ParseError, ValueError, TypeError):
            logger.info("Medication label retrieval unavailable; provider response omitted from logs.")
            return {"status": "unavailable", "medication_information": None, "candidates": [], "sources": []}

        indications: list[str] = []
        precautions: list[str] = []
        prescription_status = "unknown"
        for element in root.iter():
            local = _local_name(element.tag)
            if local == "code":
                code_title = str(element.attrib.get("displayName", "")).upper()
                if "HUMAN OTC DRUG LABEL" in code_title:
                    prescription_status = "otc"
                elif "HUMAN PRESCRIPTION DRUG LABEL" in code_title:
                    prescription_status = "prescription"
            elif local == "section":
                section_title = ""
                section_text = ""
                for child in element:
                    if _local_name(child.tag) == "title":
                        section_title = _element_text(child).lower()
                    elif _local_name(child.tag) == "text":
                        section_text = _element_text(child)
                section_text = section_text[:1600].strip()
                if section_text and "contraindication" not in section_title and (
                    "indication" in section_title or "uses" in section_title
                ):
                    indications.append(section_text)
                if section_text and ("contraindication" in section_title or "warning" in section_title or "precaution" in section_title):
                    precautions.append(section_text)

        # A product label title may identify a labeler, not a verified brand name.
        brand_names: list[str] = []
        retrieved_at = _now_iso()
        source_id = f"dailymed:{selected['setid']}"
        source = _make_source(
            source_id,
            f"DailyMed label: {selected['title']}",
            DAILYMED_LABEL_URL.format(selected["setid"]),
            "DailyMed",
            retrieved_at,
        )
        medication_information = {
            "generic_name": canonical_name,
            "brand_names": brand_names,
            "medication_class": None,
            "common_uses": indications[:3],
            "important_precautions": precautions[:4],
            "prescription_status": prescription_status,
            "source_ids": [source_id],
            "product_label_id": selected["setid"],
            "product_label_title": selected["title"],
            "label_updated": selected["published_date"] or None,
        }
        return {
            "status": "ok",
            "retrieved_at": retrieved_at,
            "medication_information": medication_information,
            "candidates": [],
            "sources": [source],
        }

    def get_patient_context(self, user_id: int) -> dict[str, Any]:
        """Read the authenticated user's minimum profile context after saved consent."""
        try:
            result = PatientWorkspaceService(db=self.db).assistant_context(user_id)
            if result["status"] == "consent_required":
                return {"status": "consent_required", "message": "Saved health context is disabled for this account.", "context": {}}
            context = {}
            for key, value in result.get("context", {}).items():
                if isinstance(value, list):
                    cleaned = [_safe_context_value(item) for item in value]
                    context[key] = [item for item in cleaned if item]
                elif isinstance(value, (int, float)) and not isinstance(value, bool):
                    context[key] = value
                else:
                    text = _safe_context_value(value)
                    if text:
                        context[key] = text
            if not context:
                return {"status": "unavailable", "message": "No health-profile details are stored for this account.", "context": {}}
            return {"status": "available", "context": context}
        except Exception:
            logger.info("Patient context retrieval unavailable; record details omitted from logs.")
            return {"status": "unavailable", "message": "Patient context could not be retrieved.", "context": {}}

    @staticmethod
    def _assistant_relevant_inputs(module: str, inputs: Any) -> dict[str, Any]:
        if not isinstance(inputs, dict):
            return {}
        labels = {
            "cardiovascular": {
                "age_years": "Age (years)", "ap_hi": "Systolic blood pressure", "ap_lo": "Diastolic blood pressure",
                "bmi": "Body mass index", "cholesterol": "Cholesterol category", "gluc": "Glucose category",
            },
            "diabetes": {
                "BMI": "Body mass index", "HighBP": "High blood pressure reported", "HighChol": "High cholesterol reported",
                "GenHlth": "Self-rated general health", "PhysActivity": "Physical activity reported",
                "Smoker": "Smoking history reported", "HeartDiseaseorAttack": "Heart disease history reported",
            },
            "kidney": {
                "bp": "Blood pressure", "bgr": "Blood glucose", "bu": "Blood urea", "sc": "Serum creatinine",
                "hemo": "Hemoglobin", "pcv": "Packed cell volume",
                "sg": "Urine specific gravity", "rbc": "Red blood cells in urine", "sod": "Sodium",
            },
        }
        result = {}
        for key, label in labels.get(module, {}).items():
            value = inputs.get(key)
            if value is not None and not isinstance(value, (dict, list)):
                if module == "diabetes" and key == "GenHlth":
                    if isinstance(value, bool):
                        continue
                    try:
                        health_code = float(value)
                    except (TypeError, ValueError):
                        continue
                    if not math.isfinite(health_code) or not health_code.is_integer():
                        continue
                    patient_label = DIABETES_GENERAL_HEALTH_LABELS.get(int(health_code))
                    if patient_label is None:
                        continue
                    result[label] = patient_label
                    continue
                result[label] = _safe_context_value(value) if isinstance(value, str) else value
        if module == "brain":
            image = inputs.get("image")
            if isinstance(image, dict):
                dimensions = [image.get("width"), image.get("height")]
                if all(isinstance(value, int) and 0 < value <= 10000 for value in dimensions):
                    result["Image dimensions"] = f"{dimensions[0]} × {dimensions[1]} pixels"
        return result

    @classmethod
    def _assessment_context(cls, assessment: dict[str, Any]) -> dict[str, Any]:
        result = assessment.get("result") if isinstance(assessment.get("result"), dict) else {}
        return {
            "id": assessment.get("id"),
            "assessment_type": assessment.get("module"),
            "assessment_date": str(assessment.get("created_at") or "")[:80],
            # Re-derive this from the stored model output so an old serialized
            # summary cannot override current MRI disagreement handling.
            "patient_interpretation": patient_interpretation(assessment),
            "relevant_recorded_information": cls._assistant_relevant_inputs(
                str(assessment.get("module") or ""), assessment.get("inputs")
            ),
            "segmentation_status": (
                result.get("segmentation", {}).get("status")
                if isinstance(result.get("segmentation"), dict)
                else None
            ),
        }

    def get_assessment_results(
        self,
        user_id: int,
        module: str | None = None,
        assessment_id: str | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        """Read consented, user-owned patient interpretations, never model internals or image bytes."""
        try:
            workspace = PatientWorkspaceService(db=self.db)
            if not workspace.assistant_consent_enabled(user_id):
                return {"status": "consent_required", "results": []}
            if module is not None and module not in {"cardiovascular", "diabetes", "kidney", "brain"}:
                return {"status": "invalid_request", "results": []}
            if assessment_id:
                assessment = workspace.get_assessment(user_id, assessment_id)
                if assessment is None or (module and assessment["module"] != module):
                    return {"status": "no_results", "results": []}
                context = self._assessment_context(assessment)
                return {
                    "status": "available",
                    "results": [context],
                    "assessment_reference": {
                        "id": assessment["id"],
                        "module": assessment["module"],
                        "created_at": assessment["created_at"],
                    },
                }

            listing = workspace.list_assessments(user_id, module=module, page=1, per_page=max(1, min(int(limit), 10)))
            results = [self._assessment_context(item) for item in listing["items"]]
            legacy_limits = {
                "heart_disease": "Legacy cardiovascular screening output; it is not a diagnosis or a 10-year event estimate.",
                "brain_tumor_multiclass": "Legacy MRI output; it is not a diagnosis or a radiologist's interpretation.",
            }
            legacy_modules = {
                "cardiovascular": ("heart_disease", "cardiovascular"),
                "diabetes": ("diabetes",),
                "kidney": ("kidney", "ckd"),
                "brain": ("brain_tumor_multiclass", "brain"),
            }
            if module is None or not results:
                legacy_types = legacy_modules.get(module) if module else None
                type_filter = " AND model_type IN (" + ", ".join("?" for _ in legacy_types) + ")" if legacy_types else ""
                legacy_params = (user_id, *legacy_types) if legacy_types else (user_id,)
                legacy = self.db.fetch_all(
                    "SELECT model_type, prediction_result, created_at FROM prediction_logs "
                    "WHERE user_id = ?" + type_filter + " ORDER BY created_at DESC, id DESC LIMIT 5",
                    legacy_params,
                )
                for row in legacy:
                    model_type = str(row["model_type"] or "unknown")[:80]
                    results.append({
                        "assessment_type": model_type,
                        "assessment_date": str(row["created_at"] or "")[:80],
                        "patient_interpretation": {
                            "state": "uncertain",
                            "main_finding": "A legacy screening result is available.",
                            "what_it_means": legacy_limits.get(model_type, "This older result has limited context and cannot confirm a diagnosis."),
                            "what_to_do_next": ["Discuss it with a healthcare professional if you have questions or concerns."],
                            "important_note": None,
                        },
                        "relevant_recorded_information": {},
                    })
            results.sort(key=lambda item: item.get("assessment_date", ""), reverse=True)
            results = results[:max(1, min(int(limit), 10))]
            return {"status": "available" if results else "no_results", "results": results}
        except Exception:
            logger.info("Assessment history unavailable; record details omitted from logs.")
            return {"status": "unavailable", "results": []}

    def build_tool_bundle(
        self,
        user_id: int,
        include_patient_context: bool,
        current_assessment_id: str | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Callable[..., Any]]]:
        """Return only approved tools. Patient identity is bound by this server-side closure."""
        definitions = [
            {
                "type": "function",
                "function": {
                    "name": "search_medical_knowledge",
                    "description": "Search MedlinePlus for general consumer health information. Send only short, lowercase generic medical terms; never include a name, date, identifier, or personal narrative.",
                    "parameters": {
                        "type": "object",
                        "properties": {"search_terms": {"type": "string", "description": "Short generic medical topic terms, at most 180 characters."}},
                        "required": ["search_terms"],
                        "additionalProperties": False,
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "lookup_medication",
                    "description": "Look up a generic medicine name and, when known, its strength or formulation in DailyMed. Do not ask for a dose or use this tool to prescribe.",
                    "parameters": {
                        "type": "object",
                        "properties": {"generic_name": {"type": "string", "description": "Generic drug name and optional exact strength/formulation, at most 120 characters."}},
                        "required": ["generic_name"],
                        "additionalProperties": False,
                    },
                },
            },
        ]
        handlers: dict[str, Callable[..., Any]] = {
            "search_medical_knowledge": self.search_medical_knowledge,
            "lookup_medication": self.lookup_medication,
        }
        if include_patient_context:
            definitions.extend(
                [
                    {
                        "type": "function",
                        "function": {
                            "name": "get_patient_context",
                            "description": "Read only this authenticated user's existing health-profile fields. Use only when relevant and consent was explicitly provided. No patient identifier is accepted.",
                            "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
                        },
                    },
                    {
                        "type": "function",
                        "function": {
                            "name": "get_assessment_results",
                            "description": "List or read this authenticated user's saved assessments after consent. Use an assessment_id returned by a previous tool result to read that exact record; use module to filter a history list. Never treat screening findings as a diagnosis. No user_id is accepted.",
                            "parameters": {
                                "type": "object",
                                "properties": {
                                    "assessment_id": {"type": "string", "description": "A previously returned assessment ID, when reading one exact record."},
                                    "module": {"type": "string", "enum": ["cardiovascular", "diabetes", "kidney", "brain"]},
                                    "limit": {"type": "integer", "minimum": 1, "maximum": 10},
                                },
                                "required": [],
                                "additionalProperties": False,
                            },
                        },
                    },
                ]
            )
            handlers["get_patient_context"] = lambda: self.get_patient_context(user_id)
            handlers["get_assessment_results"] = lambda **arguments: self.get_assessment_results(
                user_id,
                module=arguments.get("module"),
                assessment_id=arguments.get("assessment_id") or current_assessment_id,
                limit=arguments.get("limit", 5),
            )
        return definitions, handlers
