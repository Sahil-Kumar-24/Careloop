"""Deterministic Care Guide rules and patient-scoped context tests; no live DB."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import HTTPException

from backend.app import care_guide_rules, main


NOW = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)


def context_with(**overrides):
    context = {
        "symptoms": [],
        "recorded_readings": [],
        "raw_readings": [],
        "device": None,
        "source_available": {
            "symptoms": True,
            "recorded_readings": True,
            "raw_readings": True,
            "devices": True,
        },
    }
    context.update(overrides)
    return context


class CareGuideRuleTests(unittest.TestCase):
    def test_direct_urgent_symptoms_preempt_context_or_llm(self):
        for message in ("I have chest pressure", "Sudden severe confusion", "My face is drooping and speech is slurred"):
            with self.subTest(message=message):
                result = care_guide_rules.urgent_guidance_for_question(message)
                self.assertEqual(result["answer_type"], "emergency")
                self.assertIn("Do not wait", result["answer"])
                self.assertEqual(result["guidance_mode"], "rule_based")

    def test_negated_urgent_phrase_does_not_trigger_emergency_override(self):
        self.assertIsNone(care_guide_rules.urgent_guidance_for_question("I do not have chest pain; why is my pulse estimate changing?"))

    def test_sensor_question_without_readings_explains_missing_data(self):
        result = care_guide_rules.rule_based_guidance("What do my recent readings mean?", context_with(), now=NOW)
        self.assertEqual(result["answer_type"], "structured")
        self.assertIn("No sensor readings", result["answer"])
        self.assertIn("cannot rule out an emergency", result["answer"])
        self.assertEqual(result["context_summary"]["sensor_freshness"], "no_data")

    def test_fresh_poor_quality_window_explains_motion_and_suppresses_fake_values(self):
        raw = {
            "measured_at_utc": NOW - timedelta(minutes=1),
            "experimental_pulse_bpm": None,
            "experimental_spo2_percent": None,
            "ppg_quality_status": "Motion_Affected",
            "ir_count": 80000,
            "red_count": 70000,
            "accel_x_raw": 200,
            "accel_y_raw": 0,
            "accel_z_raw": 16000,
        }
        result = care_guide_rules.rule_based_guidance(
            "Why is my oxygen estimate unavailable?",
            context_with(raw_readings=[raw]),
            now=NOW,
        )
        self.assertIn("Motion Affected", result["answer"])
        self.assertIn("remain still", result["answer"])
        self.assertNotIn("SpO₂ estimate: 97", result["answer"])
        self.assertEqual(result["context_summary"]["sensor_freshness"], "fresh")

    def test_stale_estimates_are_timestamped_and_not_described_as_current(self):
        raw = {
            "measured_at_utc": NOW - timedelta(hours=1),
            "experimental_pulse_bpm": 72,
            "experimental_spo2_percent": 97,
            "ppg_quality_status": "Estimate_Available",
        }
        result = care_guide_rules.rule_based_guidance("What do my sensor readings mean?", context_with(raw_readings=[raw]), now=NOW)
        self.assertIn("stale", result["answer"])
        self.assertIn("Experimental pulse estimate: 72 BPM", result["answer"])
        self.assertEqual(result["context_summary"]["sensor_freshness"], "stale")

    def test_simulated_readings_are_not_used_as_real_measurements(self):
        row = {
            "measurement_type": "SpO2",
            "measurement_value": 98,
            "unit": "%",
            "measured_at": NOW - timedelta(minutes=1),
            "quality_status": "Simulated",
        }
        result = care_guide_rules.rule_based_guidance("What do my SpO2 readings mean?", context_with(recorded_readings=[row]), now=NOW)
        self.assertNotIn("Recorded SpO2: 98", result["answer"])
        self.assertEqual(result["context_summary"]["sensor_freshness"], "simulated_only")
        self.assertEqual(result["context_summary"]["simulated_measurement_count"], 1)

    def test_dizziness_guidance_is_available_without_sensor_data(self):
        result = care_guide_rules.rule_based_guidance("I feel dizzy. What should I do?", context_with(), now=NOW)
        self.assertIn("Sit or lie down", result["answer"])
        self.assertIn("cannot identify a cause", result["answer"])
        self.assertEqual(result["context_summary"]["sensor_freshness"], "no_data")

    def test_sleep_guidance_is_general_and_does_not_need_sensor_data(self):
        result = care_guide_rules.rule_based_guidance("How can I improve my sleep?", context_with(), now=NOW)
        self.assertIn("steady sleep and wake time", result["answer"])
        self.assertIn("not an individualized treatment plan", result["answer"])

    def test_recent_emergency_checkin_is_prioritized_only_within_24_hours(self):
        recent = {"symptom_text": "chest pain", "reported_at": NOW - timedelta(hours=1), "emergency_keyword_hit": True}
        old = {"symptom_text": "chest pain", "reported_at": NOW - timedelta(days=2), "emergency_keyword_hit": True}
        result = care_guide_rules.rule_based_guidance("Can you explain my recent readings?", context_with(symptoms=[recent]), now=NOW)
        self.assertEqual(result["answer_type"], "emergency")
        old_result = care_guide_rules.rule_based_guidance("Can you explain my recent readings?", context_with(symptoms=[old]), now=NOW)
        self.assertEqual(old_result["answer_type"], "structured")

    def test_insufficient_points_do_not_create_a_trend(self):
        two = [
            {"measurement_type": "SpO2", "measurement_value": 97, "unit": "%", "quality_status": "Good", "measured_at": NOW - timedelta(hours=i)}
            for i in (1, 2)
        ]
        summary = care_guide_rules.summarize_patient_context(context_with(recorded_readings=two), now=NOW)
        self.assertEqual(summary["observed_ranges"], {})

    def test_unavailable_sensor_sources_are_not_reported_as_empty_data(self):
        result = care_guide_rules.rule_based_guidance(
            "Why is my oxygen reading missing?",
            context_with(source_available={"symptoms": True, "recorded_readings": False, "raw_readings": False, "devices": False}),
            now=NOW,
        )
        self.assertIn("could not be loaded", result["answer"])
        self.assertEqual(result["context_summary"]["sensor_freshness"], "unavailable")


class FakeCursor:
    def __init__(self, result_sets=None):
        self.result_sets = list(result_sets or [])
        self.statements = []
        self.lastrowid = 810

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params=None):
        self.statements.append((query, params))

    def fetchone(self):
        return {"full_name": "Synthetic patient"}

    def fetchall(self):
        return self.result_sets.pop(0) if self.result_sets else []


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def cursor(self):
        return self.fake_cursor


class CareGuideApiScopeTests(unittest.TestCase):
    def test_context_endpoint_uses_only_patient_id_from_authenticated_user(self):
        cursor = FakeCursor([[], [], [], []])
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)):
            result = main.get_patient_care_guide_context({"role": "Patient", "patient_id": 41})

        self.assertEqual(result["context"]["symptom_report_count"], 0)
        self.assertTrue(cursor.statements)
        self.assertTrue(all(params and params[0] == 41 for _, params in cursor.statements))
        self.assertNotIn("patient_id", result["context"])

    def test_context_endpoint_requires_patient_identity(self):
        with self.assertRaises(HTTPException) as caught:
            main.get_patient_care_guide_context({"role": "Patient"})
        self.assertEqual(caught.exception.status_code, 403)

    def test_context_route_uses_patient_role_dependency(self):
        route = next(route for route in main.app.routes if getattr(route, "path", None) == "/patient/me/care-guide/context")
        self.assertEqual(route.methods, {"GET"})
        self.assertTrue(any(dependency.call is main.require_patient for dependency in route.dependant.dependencies))

    def test_urgent_chat_response_skips_context_queries_and_rag(self):
        cursor = FakeCursor()
        fake_module = type("FakePapersModule", (), {})()
        fake_agent = type("FakePapersAgent", (), {"process_query": staticmethod(lambda **_kwargs: self.fail("RAG must not run for urgent symptoms"))})
        fake_module.PapersAgent = fake_agent
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), \
             patch.object(main, "load_patient_context", side_effect=AssertionError("context query must be skipped")), \
             patch.dict("sys.modules", {"backend.app.agents.papers_agent": fake_module}):
            result = main.chat_with_assistant(
                main.ChatIn(message="I have chest pressure", conversation_id="synthetic-care-guide-test"),
                {"role": "Patient", "patient_id": 41, "account_id": 92},
            )

        self.assertEqual(result["answer_type"], "emergency")
        self.assertIsNone(result["context_summary"])
        self.assertEqual(result["guidance_mode"], "rule_based")
        self.assertFalse(any("FROM raw_sensor_readings" in query or "FROM symptom_reports" in query for query, _ in cursor.statements))

    def test_general_sleep_question_does_not_fetch_unrelated_sensor_or_symptom_rows(self):
        cursor = FakeCursor()
        with patch.object(main, "get_conn", return_value=FakeConnection(cursor)), \
             patch.object(main, "load_patient_context", side_effect=AssertionError("unrelated context must not be queried")):
            result = main.chat_with_assistant(
                main.ChatIn(message="How can I improve my sleep?", conversation_id="synthetic-care-guide-test"),
                {"role": "Patient", "patient_id": 41, "account_id": 92},
            )

        self.assertEqual(result["guidance_mode"], "rule_based")
        self.assertIn("steady sleep and wake time", result["answer"])
        self.assertIsNone(result["context_summary"])


if __name__ == "__main__":
    unittest.main()
