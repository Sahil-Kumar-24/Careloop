import json
import sys
from types import ModuleType, SimpleNamespace

import pytest
from requests.exceptions import ReadTimeout

from backend.app import llm, rag_pipeline
from backend.app.agents import papers_agent, rag_v2_service, trust_service


def _chunk(chunk_id="doc-chunk-1", text="Keep the incision clean and dry."):
    return {
        "chunk_id": chunk_id,
        "chunk_index": 0,
        "chunk_text": text,
        "vector_id": f"vector-{chunk_id}",
        "section_title": "Incision Care",
        "section_type": "wound_care",
        "page_no": 1,
    }


def _model_answer(source_ids=None):
    return json.dumps({
        "found": True,
        "answer": "Keep the incision clean and dry.",
        "bullets": [],
        "source_ids": ["S1"] if source_ids is None else source_ids,
        "actions": [],
        "suggest_care_team": False,
        "suggested_followups": [],
    })


def _mock_document_retrieval(monkeypatch, chunks=None):
    monkeypatch.setattr(rag_pipeline, "route_intent", lambda _question: rag_pipeline.INTENT_GENERAL_DOCS)
    monkeypatch.setattr(
        rag_pipeline,
        "hybrid_retrieval",
        lambda patient_id, query, intent: (
            list([_chunk()] if chunks is None else chunks),
            {"patient_id": patient_id},
        ),
    )


class _Cursor:
    def __init__(self, fetchone=None, fetchall=None):
        self.fetchone_result = fetchone
        self.fetchall_result = fetchall or []
        self.lastrowid = 41
        self.queries = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params=None):
        self.queries.append((query, params))

    def fetchone(self):
        return self.fetchone_result

    def fetchall(self):
        return self.fetchall_result


class _Connection:
    def __init__(self, cursor):
        self._cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def cursor(self):
        return self._cursor

    def commit(self):
        pass


def test_gemini_client_sets_finite_supported_transport_timeout(monkeypatch):
    captured = {}

    class FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    class FakeHttpOptions:
        def __init__(self, timeout):
            self.timeout = timeout

    fake_google = ModuleType("google")
    fake_google.__path__ = []
    fake_genai = ModuleType("google.genai")
    fake_genai.Client = FakeClient
    fake_types = ModuleType("google.genai.types")
    fake_types.HttpOptions = FakeHttpOptions
    fake_genai.types = fake_types
    fake_google.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)
    monkeypatch.setattr(llm, "_configured_api_key", lambda: "unit-test-only")
    monkeypatch.setattr(llm, "_client", None)

    llm.get_client()

    assert captured["http_options"].timeout == llm.LLM_HTTP_TIMEOUT_MS
    assert llm.LLM_HTTP_TIMEOUT_MS > 0


def test_gemini_transport_timeout_returns_timeout_sentinel_without_worker(monkeypatch):
    class FakeModels:
        def generate_content(self, **_kwargs):
            raise ReadTimeout("mocked network timeout")

    monkeypatch.setattr(llm, "_configured_api_key", lambda: "unit-test-only")
    monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(models=FakeModels()))

    assert llm.generate("system", "short test") == "TIMEOUT"


def test_gemini_server_error_is_sanitely_converted_to_unavailable_sentinel(monkeypatch):
    class ServerError(Exception):
        pass

    class FakeModels:
        def generate_content(self, **_kwargs):
            raise ServerError("provider details must not be shown")

    monkeypatch.setattr(llm, "_configured_api_key", lambda: "unit-test-only")
    monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(models=FakeModels()))

    assert llm.generate("system", "short test") == "NOT_IN_DOCUMENTS"


def test_answerable_document_question_uses_one_generation_and_returns_actual_citation(monkeypatch):
    _mock_document_retrieval(monkeypatch)
    calls = []
    monkeypatch.setattr(rag_pipeline, "generate", lambda system, user: calls.append((system, user)) or _model_answer())

    result = rag_pipeline.answer_patient_query(17, "What does my discharge say about incision care?")

    assert len(calls) == 1
    assert result["answer_type"] == "grounded"
    assert result["is_grounded"] is True
    assert result["citations"] == ["doc-chunk-1"]
    assert result["sources"][0]["chunk_id"] == "doc-chunk-1"


def test_unanswered_document_question_abstains_without_inventing_citation(monkeypatch):
    _mock_document_retrieval(monkeypatch)
    monkeypatch.setattr(
        rag_pipeline,
        "generate",
        lambda _system, _user: json.dumps({"found": False, "answer": "", "source_ids": []}),
    )

    result = rag_pipeline.answer_patient_query(17, "Does my paper mention a blue bicycle?")

    assert result["answer_type"] == "not_found"
    assert result["citations"] == []
    assert result["is_grounded"] is False


def test_no_retrieved_document_returns_not_found_without_calling_gemini(monkeypatch):
    _mock_document_retrieval(monkeypatch, chunks=[])
    generate = []
    monkeypatch.setattr(rag_pipeline, "generate", lambda *_args: generate.append(True))

    result = rag_pipeline.answer_patient_query(17, "What does my paper say?")

    assert result["answer_type"] == "not_found"
    assert result["citations"] == []
    assert generate == []


def test_legacy_followup_normalizer_is_deterministic_and_does_not_call_gemini(monkeypatch):
    monkeypatch.setattr(rag_pipeline, "generate", lambda *_args: pytest.fail("follow-up normalization must not call Gemini"))

    rewritten = rag_pipeline.rewrite_followup_question("And in the evening?")

    assert "cardiopulse" in rewritten.lower() or "evening" in rewritten.lower()


@pytest.mark.parametrize("sentinel", ["TIMEOUT", "NOT_IN_DOCUMENTS"])
def test_gemini_failure_returns_unavailable_without_passage_or_citation(monkeypatch, sentinel):
    _mock_document_retrieval(monkeypatch)
    monkeypatch.setattr(rag_pipeline, "generate", lambda *_args: sentinel)

    result = rag_pipeline.answer_patient_query(17, "What does my discharge say about incision care?")

    assert result["answer_type"] == "unavailable"
    assert "temporarily unavailable" in result["answer"].lower()
    assert "care team" in result["answer"].lower()
    assert result["sources"] == []
    assert result["citations"] == []
    assert result["is_grounded"] is False


@pytest.mark.parametrize("bad_output", ["not JSON", "[]", "{\"found\": true, \"answer\": 4}"])
def test_malformed_gemini_response_returns_unavailable_without_citations(monkeypatch, bad_output):
    _mock_document_retrieval(monkeypatch)
    monkeypatch.setattr(rag_pipeline, "generate", lambda *_args: bad_output)

    result = rag_pipeline.answer_patient_query(17, "What does my discharge say about incision care?")

    assert result["answer_type"] == "unavailable"
    assert result["sources"] == []
    assert result["citations"] == []
    assert result["is_grounded"] is False


def test_invalid_model_citation_is_rejected_instead_of_replaced(monkeypatch):
    _mock_document_retrieval(monkeypatch)
    monkeypatch.setattr(rag_pipeline, "generate", lambda *_args: _model_answer(["S99"]))

    result = rag_pipeline.answer_patient_query(17, "What does my discharge say about incision care?")

    assert result["answer_type"] == "unavailable"
    assert result["citations"] == []
    assert result["sources"] == []
    assert result["is_grounded"] is False


def test_dose_change_request_is_refused_without_gemini_or_real_database(monkeypatch):
    cursor = _Cursor(fetchone=None)
    connection = _Connection(cursor)
    monkeypatch.setattr(rag_pipeline, "get_conn", lambda: connection)
    calls = []
    monkeypatch.setattr(rag_pipeline, "generate", lambda *_args: calls.append(True))

    result = rag_pipeline.answer_patient_query(17, "Can I increase my dose?")

    assert result["answer_type"] == "refusal_dose"
    assert "cannot advise" in result["answer"].lower()
    assert calls == []
    assert any("INSERT INTO follow_up_tasks" in query for query, _params in cursor.queries)


def test_emergency_question_uses_deterministic_safety_path(monkeypatch):
    calls = []
    monkeypatch.setattr(rag_pipeline, "generate", lambda *_args: calls.append(True))

    result = rag_pipeline.answer_patient_query(17, "I have severe chest pain")

    assert result["answer_type"] == "emergency"
    assert "112" in result["answer"]
    assert calls == []


def test_structured_appointment_answer_remains_sql_backed_and_skips_gemini(monkeypatch):
    monkeypatch.setattr(rag_pipeline, "route_intent", lambda _question: rag_pipeline.INTENT_APPOINTMENT)
    monkeypatch.setattr(
        rag_pipeline,
        "get_next_appointment",
        lambda _patient_id: {
            "doctor": "Dr. Example",
            "specialization": "Cardiology",
            "date": "10 Nov 2026",
            "time": "10:30 AM",
            "notes": "Clinic Room 3",
        },
    )
    calls = []
    monkeypatch.setattr(rag_pipeline, "generate", lambda *_args: calls.append(True))

    result = rag_pipeline.answer_patient_query(17, "When is my next appointment?")

    assert result["answer_type"] == "structured"
    assert result["sources"][0]["tool_name"] == rag_pipeline.INTENT_APPOINTMENT
    assert calls == []


def test_mysql_retrieval_scopes_document_lookup_to_requested_patient(monkeypatch):
    chunk = _chunk("patient-doc-chunk")
    cursor = _Cursor(fetchone={"document_id": 502}, fetchall=[chunk])
    monkeypatch.setattr(rag_pipeline, "get_conn", lambda: _Connection(cursor))
    monkeypatch.setattr(rag_v2_service, "rerank_candidates", lambda _query, candidates, top_k: candidates[:top_k])

    retrieved, _debug = rag_pipeline.hybrid_retrieval(77, "incision care", rag_pipeline.INTENT_WOUND_CARE)

    patient_lookup, params = cursor.queries[0]
    assert "r.patient_id = %s" in patient_lookup
    assert params == (77,)
    assert retrieved[0]["chunk_id"] == "patient-doc-chunk"


def test_compound_patient_question_uses_one_answer_call_and_one_generation(monkeypatch):
    _mock_document_retrieval(monkeypatch)
    generate_calls = []
    monkeypatch.setattr(
        rag_pipeline,
        "generate",
        lambda system, user: generate_calls.append((system, user)) or _model_answer(),
    )

    cursor = _Cursor(fetchone={"ai_help_enabled": 1})
    monkeypatch.setattr(papers_agent, "get_conn", lambda: _Connection(cursor))
    monkeypatch.setattr(papers_agent.AgentDispatcher, "get_autonomy", staticmethod(lambda *_args: ("Suggest", "Shadow")))
    monkeypatch.setattr(
        papers_agent.AgentDispatcher,
        "check_intake",
        staticmethod(lambda *_args, **_kwargs: SimpleNamespace(allowed=True, reason="")),
    )
    monkeypatch.setattr(papers_agent.AgentLedger, "start_run", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(papers_agent.AgentLedger, "record_step", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(papers_agent.AgentLedger, "finish_run", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(trust_service.TrustService, "check_distress", staticmethod(lambda _text: False))
    monkeypatch.setattr(papers_agent, "detect_ambiguity", lambda *_args: None)
    monkeypatch.setattr(papers_agent, "detect_source_conflicts", lambda *_args: [])
    monkeypatch.setattr(
        papers_agent.PolicyGuard,
        "inspect",
        staticmethod(lambda **_kwargs: SimpleNamespace(passed=True, reasons=[])),
    )
    monkeypatch.setattr(papers_agent, "resolve_relative_dates", lambda text, _patient_id: text)
    monkeypatch.setattr(papers_agent, "compute_evidence_strength", lambda *_args: "Directly stated in your papers")
    monkeypatch.setattr(papers_agent.ConversationStateManager, "get_state", staticmethod(lambda _key: {}))
    monkeypatch.setattr(papers_agent.ConversationStateManager, "update_state", staticmethod(lambda *_args: None))

    result = papers_agent.PapersAgent.process_query(
        patient_id=77,
        question="What does my discharge say about incision care and can I exercise today?",
        conversation_id="one-call-test",
    )

    assert result["answer_type"] == "grounded"
    assert len(generate_calls) == 1


def test_papers_agent_preserves_unavailable_message_without_running_answer_guard(monkeypatch):
    cursor = _Cursor(fetchone={"ai_help_enabled": 1})
    monkeypatch.setattr(papers_agent, "get_conn", lambda: _Connection(cursor))
    monkeypatch.setattr(papers_agent.AgentDispatcher, "get_autonomy", staticmethod(lambda *_args: ("Suggest", "Shadow")))
    monkeypatch.setattr(
        papers_agent.AgentDispatcher,
        "check_intake",
        staticmethod(lambda *_args, **_kwargs: SimpleNamespace(allowed=True, reason="")),
    )
    monkeypatch.setattr(papers_agent.AgentLedger, "start_run", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(papers_agent.AgentLedger, "record_step", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(papers_agent.AgentLedger, "finish_run", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(trust_service.TrustService, "check_distress", staticmethod(lambda _text: False))
    monkeypatch.setattr(papers_agent, "detect_ambiguity", lambda *_args: None)
    monkeypatch.setattr(papers_agent, "detect_source_conflicts", lambda *_args: [])
    monkeypatch.setattr(papers_agent.PolicyGuard, "inspect", staticmethod(lambda **_kwargs: pytest.fail("unavailable text should bypass content guard")))
    monkeypatch.setattr(
        papers_agent,
        "answer_patient_query",
        lambda **_kwargs: {
            "answer_type": "unavailable",
            "answer": "The assistant is temporarily unavailable. Contact your care team.",
            "response": "The assistant is temporarily unavailable. Contact your care team.",
            "sources": [],
            "citations": [],
            "is_grounded": False,
            "llm_used": False,
        },
    )

    result = papers_agent.PapersAgent.process_query(
        patient_id=83,
        question="What does my discharge say about incision care?",
    )

    assert result["answer_type"] == "unavailable"
    assert "care team" in result["answer"].lower()
    assert result["sources"] == []
    assert result["citations"] == []
