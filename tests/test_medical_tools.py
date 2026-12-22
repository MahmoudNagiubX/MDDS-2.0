from __future__ import annotations

from dataclasses import dataclass

import pytest
import requests

from app.core.managers.database_manager import db_manager
from app.services.authentication.auth_service import auth_service
from app.services.chatbot.medical_tools import MedicalTools
from app.services.patient_workspace_service import PatientWorkspaceService


@dataclass
class FakeResponse:
    content: bytes = b""
    data: object = None
    status_code: int = 200

    def json(self):
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, url, *, params=None, timeout=None, headers=None, allow_redirects=True):
        self.calls.append(
            {
                "url": url,
                "params": params,
                "timeout": timeout,
                "headers": headers,
                "allow_redirects": allow_redirects,
            }
        )
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def make_tools(responses):
    session = FakeSession(responses)
    return MedicalTools(db=db_manager, http_session=session, sleeper=lambda _seconds: None), session


def test_medlineplus_returns_verified_topic_and_sanitizes_identifiers():
    xml = b'''<?xml version="1.0"?>
    <nlmSearchResult><list><document url="https://medlineplus.gov/diabetes.html">
      <content name="title">Diabetes</content>
      <content name="fullSummary"><p>Diabetes affects blood glucose.</p></content>
    </document></list></nlmSearchResult>'''
    tools, session = make_tools([FakeResponse(content=xml)])

    result = tools.search_medical_knowledge(
        "diabetes my name is Alice email alice@example.test phone 555-123-4567 patient 123456789"
    )

    assert result["status"] == "ok"
    assert result["results"][0]["title"] == "Diabetes"
    assert result["results"][0]["summary"] == "Diabetes affects blood glucose."
    assert result["sources"][0]["url"] == "https://medlineplus.gov/diabetes.html"
    query = session.calls[0]["params"]["term"]
    assert "alice" not in query and "example.test" not in query
    assert "123456789" not in query and "555" not in query


def test_medlineplus_no_results_is_explicit():
    tools, _session = make_tools(
        [FakeResponse(content=b'<nlmSearchResult><list /></nlmSearchResult>')]
    )
    assert tools.search_medical_knowledge("rare health topic") == {
        "status": "no_results",
        "results": [],
        "sources": [],
    }


def test_known_drug_monograph_retrieves_purpose_without_directions():
    tools, session = make_tools([FakeResponse(content=(
        b'<section><div id="why" class="section"><p>Ibuprofen is an NSAID.</p></div></section>'
        b'<section><div id="how"><p>Do not extract directions.</p></div></section>'
    ))])
    result = tools.get_drug_monograph("ibuprofen")
    assert result["results"][0]["summary"] == "Ibuprofen is an NSAID."
    assert result["sources"][0]["url"] == "https://medlineplus.gov/druginfo/meds/a682159.html"
    assert session.calls[0]["allow_redirects"] is False
    assert tools.get_drug_monograph("unknown") is None


def test_medlineplus_reuses_a_bounded_topic_cache():
    tools, session = make_tools(
        [
            FakeResponse(
                content=b'<nlmSearchResult><list><document url="https://medlineplus.gov/diabetes.html"><content name="title">Diabetes</content><content name="snippet">Health topic.</content></document></list></nlmSearchResult>'
            )
        ]
    )

    first = tools.search_medical_knowledge("diabetes")
    second = tools.search_medical_knowledge("diabetes")

    assert first == second
    assert len(session.calls) == 1


def test_medlineplus_invalid_xml_and_timeout_fail_safely():
    invalid_xml, _ = make_tools([FakeResponse(content=b"<!DOCTYPE x><x/>")])
    assert invalid_xml.search_medical_knowledge("blood pressure")["status"] == "unavailable"

    timeout, timeout_session = make_tools([requests.Timeout("timed out"), requests.Timeout("timed out")])
    assert timeout.search_medical_knowledge("blood pressure")["status"] == "unavailable"
    assert len(timeout_session.calls) == 2


def test_provider_redirects_are_not_followed():
    tools, session = make_tools([FakeResponse(status_code=302)])

    result = tools.search_medical_knowledge("blood pressure")

    assert result["status"] == "unavailable"
    assert len(session.calls) == 1
    assert session.calls[0]["allow_redirects"] is False


def test_dailymed_returns_one_product_specific_label_and_precautions():
    names = {"data": [{"drug_name": "METFORMIN HYDROCHLORIDE", "name_type": "G"}]}
    spls = {
        "data": [
            {
                "title": "METFORMIN HYDROCHLORIDE 500 MG TABLET [EXAMPLE LABELER]",
                "setid": "11111111-2222-4333-8444-555555555555",
                "published_date": "Jan 01, 2025",
            }
        ]
    }
    label = b'''<?xml version="1.0"?>
    <document xmlns="urn:hl7-org:v3">
      <code displayName="HUMAN PRESCRIPTION DRUG LABEL" />
      <section><title>INDICATIONS AND USAGE</title><text><paragraph>Indication text from this label.</paragraph></text></section>
      <section><title>CONTRAINDICATIONS</title><text><paragraph>Contraindication text from this label.</paragraph></text></section>
      <section><title>WARNINGS AND PRECAUTIONS</title><text><paragraph>Warning text from this label.</paragraph></text></section>
      <section><title>DOSAGE AND ADMINISTRATION</title><text><paragraph>Do not turn label dosing into personal advice.</paragraph></text></section>
    </document>'''
    tools, session = make_tools(
        [FakeResponse(data=names), FakeResponse(data=spls), FakeResponse(content=label)]
    )

    result = tools.lookup_medication("metformin 500 mg tablet")

    assert result["status"] == "ok"
    info = result["medication_information"]
    assert info["generic_name"] == "METFORMIN HYDROCHLORIDE"
    assert info["product_label_id"] == "11111111-2222-4333-8444-555555555555"
    assert info["prescription_status"] == "prescription"
    assert info["brand_names"] == []
    assert info["common_uses"] == ["Indication text from this label."]
    assert "Contraindication text" in " ".join(info["important_precautions"])
    assert "Do not turn label dosing" not in " ".join(info["common_uses"] + info["important_precautions"])
    assert result["sources"][0]["provider"] == "DailyMed"
    assert len(session.calls) == 3


def test_dailymed_ambiguous_name_returns_separate_candidates_without_combining_labels():
    names = {
        "data": [
            {"drug_name": "METFORMIN HYDROCHLORIDE", "name_type": "G"},
            {"drug_name": "SITAGLIPTIN AND METFORMIN HYDROCHLORIDE", "name_type": "G"},
        ]
    }
    spls = {
        "data": [
            {"title": "METFORMIN HYDROCHLORIDE 500 MG TABLET [LABELER A]", "setid": "11111111-2222-4333-8444-555555555555"},
            {"title": "METFORMIN HYDROCHLORIDE 500 MG TABLET [LABELER B]", "setid": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"},
        ]
    }
    tools, session = make_tools([FakeResponse(data=names), FakeResponse(data=spls)])

    result = tools.lookup_medication("metformin")

    assert result["status"] == "ambiguous"
    assert result["medication_information"] is None
    assert len(result["candidates"]) == 2
    assert all("sitagliptin" not in candidate["title"].lower() for candidate in result["candidates"])
    assert result["sources"][0]["provider"] == "DailyMed"
    assert result["sources"][0]["url"].startswith("https://dailymed.nlm.nih.gov/")
    assert len(session.calls) == 2  # No label is chosen without formulation details.


def test_dailymed_handles_no_match_and_malformed_provider_data():
    no_match, _ = make_tools([FakeResponse(data={"data": []})])
    assert no_match.lookup_medication("unknown compound")["status"] == "no_results"

    malformed, _ = make_tools([FakeResponse(data=ValueError("invalid json"))])
    assert malformed.lookup_medication("metformin")["status"] == "unavailable"


def test_dailymed_does_not_claim_no_match_when_listing_omits_requested_strength():
    names = {"data": [{"drug_name": "HYDROXYUREA", "name_type": "G"}]}
    spls = {
        "data": [
            {
                "title": "HYDROXYUREA CAPSULE [EXAMPLE LABELER]",
                "setid": "11111111-2222-4333-8444-555555555555",
            }
        ],
        "metadata": {"total_elements": 1},
    }
    tools, session = make_tools([FakeResponse(data=names), FakeResponse(data=spls)])

    result = tools.lookup_medication("hydroxyurea 500 mg capsule")

    assert result["status"] == "ambiguous"
    assert result["medication_information"] is None
    assert result["sources"][0]["provider"] == "DailyMed"
    assert len(session.calls) == 2


def test_dailymed_does_not_select_from_an_incomplete_paginated_search():
    names = {"data": [{"drug_name": "METFORMIN HYDROCHLORIDE", "name_type": "G"}]}
    spls = {
        "data": [
            {
                "title": "METFORMIN HYDROCHLORIDE 500 MG TABLET [EXAMPLE LABELER]",
                "setid": "11111111-2222-4333-8444-555555555555",
            }
        ],
        "metadata": {"total_elements": 101},
    }
    tools, session = make_tools([FakeResponse(data=names), FakeResponse(data=spls)])

    result = tools.lookup_medication("metformin 500 mg tablet")

    assert result["status"] == "ambiguous"
    assert result["sources"][0]["provider"] == "DailyMed"
    assert len(session.calls) == 2


def test_dailymed_does_not_assume_unspecified_extended_release_form():
    names = {"data": [{"drug_name": "METFORMIN HYDROCHLORIDE", "name_type": "G"}]}
    spls = {
        "data": [
            {
                "title": "METFORMIN HYDROCHLORIDE 500 MG TABLET, EXTENDED RELEASE [EXAMPLE LABELER]",
                "setid": "11111111-2222-4333-8444-555555555555",
            }
        ],
        "metadata": {"total_elements": 1},
    }
    tools, session = make_tools([FakeResponse(data=names), FakeResponse(data=spls)])

    result = tools.lookup_medication("metformin 500 mg tablet")

    assert result["status"] == "ambiguous"
    assert result["medication_information"] is None
    assert result["sources"][0]["provider"] == "DailyMed"
    assert len(session.calls) == 2


def test_drug_name_formulation_abbreviations_do_not_corrupt_active_ingredient():
    assert MedicalTools._clean_drug_name("metformin 500 mg ER tablet")[0] == "metformin"
    assert MedicalTools._clean_drug_name("sertraline")[0] == "sertraline"


def test_patient_context_uses_only_fields_that_exist_and_never_returns_identity(app):
    success, _ = auth_service.register("tool-context", "tool-context@example.test", "test-password")
    assert success
    user = auth_service.login("tool-context@example.test", "test-password")[1]
    tools = MedicalTools(db=db_manager, http_session=FakeSession([]))

    result = tools.get_patient_context(user.id)

    assert result["status"] == "consent_required"
    assert "username" not in str(result).lower()
    assert "email" not in str(result).lower()


def test_patient_context_redacts_identifiers_embedded_in_health_fields():
    class ProfileDB:
        def fetch_one(self, query, _params=()):
            if "FROM users" in query:
                return {"id": 17}
            assert "FROM patient_profiles" in query
            return {
                "user_id": 17,
                "date_of_birth": "1984-01-01",
                "sex": None,
                "height_cm": None,
                "weight_kg": None,
                "medical_conditions_json": "[]",
                "known_allergies_json": '["Penicillin; patient name is Alice Example; email alice@example.test; phone 555-123-4567"]',
                "current_medications_json": "[]",
                "family_history_json": "[]",
                "smoking_status": None,
                "physical_activity": None,
                "assistant_context_consent": 1,
                "updated_at": "2026-01-01",
            }

    tools = MedicalTools(db=ProfileDB(), http_session=FakeSession([]))

    result = tools.get_patient_context(17)

    assert result["status"] == "available"
    assert result["context"]["age_years"] == 42
    assert "Alice Example" not in str(result)
    assert "alice@example.test" not in str(result)
    assert "555-123-4567" not in str(result)


def test_assessment_results_are_scoped_to_the_trusted_user_id(app):
    for name in ("assessment-a", "assessment-b"):
        success, _ = auth_service.register(f"{name}", f"{name}@example.test", "test-password")
        assert success
    alice = auth_service.login("assessment-a@example.test", "test-password")[1]
    bob = auth_service.login("assessment-b@example.test", "test-password")[1]
    workspace = PatientWorkspaceService(db_manager)
    workspace.update_profile(alice.id, {"assistant_context_consent": True})
    workspace.update_profile(bob.id, {"assistant_context_consent": True})
    for user, value in ((alice, "synthetic result A"), (bob, "synthetic result B")):
        db_manager.execute(
            "INSERT INTO prediction_logs (user_id, model_type, prediction_result, probability, created_at) "
            "VALUES (?, 'heart_disease', ?, 0.61, '2026-01-01T00:00:00Z')",
            (user.id, value),
        )
    tools = MedicalTools(db=db_manager, http_session=FakeSession([]))

    result = tools.get_assessment_results(alice.id)

    assert [item["assessment_type"] for item in result["results"]] == ["heart_disease"]
    assert result["results"][0]["patient_interpretation"]["state"] == "uncertain"
    assert "synthetic result A" not in str(result)
    assert "0.61" not in str(result)
    definitions, handlers = tools.build_tool_bundle(alice.id, include_patient_context=True)
    names = {item["function"]["name"] for item in definitions}
    assert "get_assessment_results" in names
    assert "patient_id" not in str(definitions)
    assert handlers["get_assessment_results"]() == result


def test_saved_assessment_context_uses_patient_interpretation_and_enforces_record_ownership(app):
    for name in ("assessment-owner-a", "assessment-owner-b"):
        success, message = auth_service.register(f"{name}", f"{name}@example.test", "test-password")
        assert success, message
    owner = auth_service.login("assessment-owner-a@example.test", "test-password")[1]
    other = auth_service.login("assessment-owner-b@example.test", "test-password")[1]
    workspace = PatientWorkspaceService(db_manager)
    workspace.update_profile(owner.id, {"assistant_context_consent": True})
    workspace.update_profile(other.id, {"assistant_context_consent": True})
    own_id = "c9fd7ae2-d20d-4bee-92db-88dcd5a4150a"
    other_id = "c9fd7ae2-d20d-4bee-92db-88dcd5a4150b"
    for user, assessment_id, score in ((owner, own_id, 0.83), (other, other_id, 0.17)):
        workspace.create_assessment(user.id, {
            "id": assessment_id,
            "module": "kidney",
            "model": {"id": "kidney_catboost", "version": "test"},
            "inputs": {"sc": 1.4, "bp": 90},
            "result": {"classification": "screen_positive", "model_score": score, "decision_threshold": 0.58},
            "explanation": {"features": [{"name": "sc", "contribution": 0.5}]},
        })

    tools = MedicalTools(db=db_manager, http_session=FakeSession([]))
    latest = tools.get_assessment_results(owner.id, module="kidney")
    own_record = tools.get_assessment_results(owner.id, assessment_id=own_id)
    other_record = tools.get_assessment_results(owner.id, assessment_id=other_id)

    assert latest["status"] == "available"
    assert latest["results"][0]["patient_interpretation"]["state"] == "screening_finding"
    assert latest["results"][0]["relevant_recorded_information"]["Serum creatinine"] == 1.4
    assert "model_score" not in str(latest)
    assert "contribution" not in str(latest)
    assert own_record["assessment_reference"]["id"] == own_id
    assert own_record["results"][0]["patient_interpretation"] == latest["results"][0]["patient_interpretation"]
    assert other_record == {"status": "no_results", "results": []}


def test_patient_context_translates_diabetes_health_code_and_omits_unmapped_kidney_code():
    diabetes = MedicalTools._assistant_relevant_inputs(
        "diabetes", {"GenHlth": 3, "BMI": 27}
    )
    assert diabetes["Self-rated general health"] == "Good"
    assert diabetes["Body mass index"] == 27

    unknown_diabetes = MedicalTools._assistant_relevant_inputs("diabetes", {"GenHlth": 9})
    assert "Self-rated general health" not in unknown_diabetes

    kidney = MedicalTools._assistant_relevant_inputs("kidney", {"al": 0, "sc": 1.2})
    assert "Urine albumin category" not in kidney
    assert kidney["Serum creatinine"] == 1.2
