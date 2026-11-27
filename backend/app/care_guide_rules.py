"""Patient-scoped, explainable Care Guide context and rule-based guidance.

This module is deliberately deterministic. It describes recorded facts and
prototype limitations; it does not diagnose, decide whether a patient is
healthy, or recommend medication changes.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional

from .safety import is_dose_change_question


logger = logging.getLogger(__name__)
CONTEXT_WINDOW_DAYS = 7
SENSOR_FRESH_MINUTES = 10
DEVICE_RECENT_MINUTES = 5
_MAX_SENSOR_ROWS = 100
_MAX_SYMPTOM_ROWS = 10


def _safe_execute(fetch_cursor, query: str, params: tuple, source: str) -> tuple[List[Dict[str, Any]], bool]:
    try:
        fetch_cursor.execute(query, params)
        return list(fetch_cursor.fetchall() or []), True
    except Exception as exc:  # A missing optional table must not break chat.
        logger.warning("Care Guide %s context unavailable (%s).", source, type(exc).__name__)
        return [], False


def load_patient_context(cursor, patient_id: int) -> Dict[str, Any]:
    """Read only a bounded, authenticated patient's recent symptom and sensor context."""
    symptoms, symptoms_available = _safe_execute(
        cursor,
        """SELECT symptom_report_id, symptom_text, pain_level, reported_at,
                  emergency_keyword_hit
           FROM symptom_reports
           WHERE patient_id = %s AND reported_at >= NOW() - INTERVAL 7 DAY
           ORDER BY reported_at DESC LIMIT %s""",
        (patient_id, _MAX_SYMPTOM_ROWS),
        "symptom",
    )
    recorded_readings, recorded_available = _safe_execute(
        cursor,
        """SELECT reading_id, measurement_type, measurement_value, unit,
                  measured_at, quality_status
           FROM sensor_readings
           WHERE patient_id = %s AND measured_at >= NOW() - INTERVAL 7 DAY
           ORDER BY measured_at DESC LIMIT %s""",
        (patient_id, _MAX_SENSOR_ROWS),
        "recorded sensor",
    )
    raw_readings, raw_available = _safe_execute(
        cursor,
        """SELECT r.*, d.last_seen_at AS device_last_seen_at
           FROM raw_sensor_readings r
           LEFT JOIN devices d
             ON d.device_id = r.device_id AND d.patient_id = r.patient_id
           WHERE r.patient_id = %s
           ORDER BY r.measured_at_utc DESC, r.raw_reading_id DESC LIMIT %s""",
        (patient_id, _MAX_SENSOR_ROWS),
        "raw device",
    )
    devices, devices_available = _safe_execute(
        cursor,
        """SELECT last_seen_at FROM devices
           WHERE patient_id = %s
           ORDER BY last_seen_at DESC LIMIT 1""",
        (patient_id,),
        "device status",
    )
    return {
        "symptoms": symptoms,
        "recorded_readings": recorded_readings,
        "raw_readings": raw_readings,
        "device": devices[0] if devices else None,
        "source_available": {
            "symptoms": symptoms_available,
            "recorded_readings": recorded_available,
            "raw_readings": raw_available,
            "devices": devices_available,
        },
    }


def _as_utc(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    parsed = value
    if not isinstance(parsed, datetime):
        try:
            parsed = datetime.fromisoformat(str(parsed).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
    if parsed.tzinfo is None:
        # CareLoop stores DATETIME values as UTC for device timestamps.
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _iso(value: Any) -> Optional[str]:
    parsed = _as_utc(value)
    return parsed.isoformat(timespec="seconds") if parsed else None


def _minutes_old(value: Any, now: datetime) -> Optional[float]:
    parsed = _as_utc(value)
    if not parsed:
        return None
    return max(0.0, (now - parsed).total_seconds() / 60.0)


def _number(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _within_window(value: Any, now: datetime) -> bool:
    parsed = _as_utc(value)
    return bool(parsed and now - timedelta(days=CONTEXT_WINDOW_DAYS) <= parsed <= now + timedelta(minutes=5))


def summarize_patient_context(context: Dict[str, Any], now: Optional[datetime] = None) -> Dict[str, Any]:
    """Create a small UI-safe summary; never return symptom text or device keys."""
    now = _as_utc(now or datetime.now(timezone.utc)) or datetime.now(timezone.utc)
    raw_rows = [
        row for row in context.get("raw_readings", [])
        if _within_window(row.get("measured_at_utc"), now)
    ]
    recorded_rows = [
        row for row in context.get("recorded_readings", [])
        if _within_window(row.get("measured_at"), now)
    ]
    symptoms = [
        row for row in context.get("symptoms", [])
        if _within_window(row.get("reported_at"), now)
    ]

    latest_raw = raw_rows[0] if raw_rows else None
    latest_time_candidates = []
    if latest_raw:
        latest_time_candidates.append(latest_raw.get("measured_at_utc"))
    latest_time_candidates.extend(
        row.get("measured_at")
        for row in recorded_rows
        if str(row.get("quality_status") or "").lower() != "simulated"
    )
    parsed_candidates = [(_as_utc(value), value) for value in latest_time_candidates]
    parsed_candidates = [(parsed, original) for parsed, original in parsed_candidates if parsed]
    latest_time = max(parsed_candidates, key=lambda pair: pair[0])[1] if parsed_candidates else None
    age_minutes = _minutes_old(latest_time, now)
    if age_minutes is None:
        simulated_times = [row.get("measured_at") for row in recorded_rows if str(row.get("quality_status") or "").lower() == "simulated"]
        simulated_parsed = [(_as_utc(value), value) for value in simulated_times]
        simulated_parsed = [(parsed, original) for parsed, original in simulated_parsed if parsed]
        if simulated_parsed:
            latest_time = max(simulated_parsed, key=lambda pair: pair[0])[1]
            age_minutes = _minutes_old(latest_time, now)
            sensor_freshness = "simulated_only"
        elif not (
            context.get("source_available", {}).get("recorded_readings", True)
            or context.get("source_available", {}).get("raw_readings", True)
        ):
            sensor_freshness = "unavailable"
        else:
            sensor_freshness = "no_data"
    elif age_minutes <= SENSOR_FRESH_MINUTES:
        sensor_freshness = "fresh"
    else:
        sensor_freshness = "stale"

    latest_recorded_by_type: Dict[str, Dict[str, Any]] = {}
    for row in recorded_rows:
        kind = str(row.get("measurement_type") or "Unknown")
        if kind not in latest_recorded_by_type:
            value = _number(row.get("measurement_value"))
            latest_recorded_by_type[kind] = {
                "measurement_type": kind,
                "value": value,
                "unit": str(row.get("unit") or ""),
                "measured_at": _iso(row.get("measured_at")),
                "quality": str(row.get("quality_status") or "Unknown"),
            }

    experimental = None
    raw_sample = None
    if latest_raw:
        quality = str(latest_raw.get("ppg_quality_status") or "Unavailable")
        estimates_allowed = quality in {"Estimate_Available", "Partial_Estimate"}
        raw_sample = {
            "ir_count": latest_raw.get("ir_count"),
            "red_count": latest_raw.get("red_count"),
            "accel_x_raw": latest_raw.get("accel_x_raw"),
            "accel_y_raw": latest_raw.get("accel_y_raw"),
            "accel_z_raw": latest_raw.get("accel_z_raw"),
            "measured_at": _iso(latest_raw.get("measured_at_utc")),
        }
        experimental = {
            "pulse_bpm": _number(latest_raw.get("experimental_pulse_bpm")) if estimates_allowed else None,
            "spo2_percent": _number(latest_raw.get("experimental_spo2_percent")) if estimates_allowed else None,
            "quality": quality,
            "measured_at": _iso(latest_raw.get("measured_at_utc")),
            "sample_count": latest_raw.get("ppg_sample_count"),
            "sample_rate_hz": latest_raw.get("ppg_sample_rate_hz"),
            "algorithm_id": latest_raw.get("ppg_algorithm_id"),
            "motion_range_raw": {
                "x": latest_raw.get("motion_range_x_raw"),
                "y": latest_raw.get("motion_range_y_raw"),
                "z": latest_raw.get("motion_range_z_raw"),
            },
        }

    good_by_type: Dict[str, List[float]] = {}
    for row in recorded_rows:
        if str(row.get("quality_status") or "").lower() != "good":
            continue
        kind = str(row.get("measurement_type") or "Unknown")
        value = _number(row.get("measurement_value"))
        if value is not None:
            good_by_type.setdefault(kind, []).append(value)
    observed_ranges = {
        kind: {"count": len(values), "min": min(values), "max": max(values)}
        for kind, values in good_by_type.items()
        if len(values) >= 3
    }

    device = context.get("device") or {}
    device_last_seen = device.get("last_seen_at")
    device_age = _minutes_old(device_last_seen, now)
    if device_age is None:
        device_status = "unknown"
    elif device_age <= DEVICE_RECENT_MINUTES:
        device_status = "seen_recently"
    else:
        device_status = "not_seen_recently"

    return {
        "window_days": CONTEXT_WINDOW_DAYS,
        "sensor_freshness": sensor_freshness,
        "sensor_age_minutes": round(age_minutes, 1) if age_minutes is not None else None,
        "latest_sensor_at": _iso(latest_time),
        "device_status": device_status,
        "device_last_seen_at": _iso(device_last_seen),
        "recorded_measurements": list(latest_recorded_by_type.values()),
        "latest_raw_sample": raw_sample,
        "simulated_measurement_count": sum(
            1 for row in recorded_rows if str(row.get("quality_status") or "").lower() == "simulated"
        ),
        "experimental_estimates": experimental,
        "observed_ranges": observed_ranges,
        "symptom_report_count": len(symptoms),
        "latest_symptom_at": _iso(symptoms[0].get("reported_at")) if symptoms else None,
        "latest_symptom_pain_level": symptoms[0].get("pain_level") if symptoms else None,
        "sources": {
            "patient_symptoms": "available" if context.get("source_available", {}).get("symptoms", True) else "unavailable",
            "recorded_sensor_readings": "available" if context.get("source_available", {}).get("recorded_readings", True) else "unavailable",
            "raw_device_readings": "available" if context.get("source_available", {}).get("raw_readings", True) else "unavailable",
        },
    }


_URGENT_PATTERNS = (
    re.compile(r"\b(chest\s+(?:pain|pressure|tightness)|heart\s+attack|can't\s+breathe|cannot\s+breathe|difficulty\s+breathing|trouble\s+breathing|short\s+of\s+breath|shortness\s+of\s+breath|unconscious|fainted|passed\s+out|severe\s+bleeding|heavy\s+bleeding|seizure|choking|collapsed|stroke)\b", re.I),
    re.compile(r"\b(face\s+(?:is\s+)?droop(?:ing)?|drooping\s+face|one[- ]sided\s+(?:weakness|numbness)|slurred\s+speech|speech\s+(?:is\s+)?slurred|sudden\s+severe\s+confusion|suddenly\s+confused|bleeding\s+that\s+won't\s+stop)\b", re.I),
)
_NEGATION = re.compile(r"\b(?:no|not|never|without|denies?|don't have|do not have|isn't having|aren't having)\s+(?:currently\s+)?(?:any\s+)?(?:the\s+)?$", re.I)


def _has_urgent_symptom(text: str) -> bool:
    if not text:
        return False
    for pattern in _URGENT_PATTERNS:
        for match in pattern.finditer(text):
            prefix = text[max(0, match.start() - 45):match.start()]
            if not _NEGATION.search(prefix):
                return True
    # Hindi urgent phrases already used by the project's emergency detector.
    hindi_terms = (
        "सीने में दर्द", "सीने में तेज दर्द", "सांस नहीं", "सांस लेने में तकलीफ",
        "सांस लेने में परेशानी", "सांस फूलना", "बेहोश", "बहुत खून", "अत्यधिक रक्तस्राव",
    )
    lowered = text.lower()
    for term in hindi_terms:
        position = lowered.find(term)
        if position >= 0 and not _NEGATION.search(lowered[max(0, position - 45):position]):
            return True
    return False


def _format_guidance(sections: Iterable[tuple[str, str]]) -> str:
    return "\n\n".join(f"{heading}: {body}" for heading, body in sections if body)


def _rule_result(
    *,
    answer_type: str,
    rule_id: str,
    sections: List[tuple[str, str]],
    sources: List[str],
    context_summary: Dict[str, Any],
) -> Dict[str, Any]:
    explanation = {
        "mode": "rule_based",
        "rule_id": rule_id,
        "sources": sources,
        "limitations": "This prototype does not diagnose. Device estimates are experimental, may be stale or unreliable, and cannot rule out an emergency.",
    }
    return {
        "answer": _format_guidance(sections),
        "answer_type": answer_type,
        "is_grounded": False,
        "guidance_mode": "rule_based",
        "explanation": explanation,
        "context_summary": context_summary,
        "bullets": [],
        "sources": [],
        "suggestions": [],
        "actions": [],
        "can_ask_care_team": True,
        "citations": [],
    }


def urgent_guidance_for_question(question: str, language: str = "en") -> Optional[Dict[str, Any]]:
    """Urgent symptom gate; called before context queries and any LLM request."""
    if not _has_urgent_symptom(question):
        return None
    language = "hi" if language == "hi" else "en"
    if language == "hi":
        sections = [
            ("तुरंत क्या करें", "यह आपात स्थिति हो सकती है। अभी स्थानीय आपातकालीन सेवा को कॉल करें (भारत में 112)। इस चैट या किसी सेंसर रीडिंग का इंतज़ार न करें। यदि सुरक्षित हो, किसी पास के व्यक्ति को अपने साथ रहने के लिए कहें।"),
            ("सीमाएँ", "यह चैट आपातकालीन सेवाओं को कॉल नहीं कर सकती। सामान्य या प्रयोगात्मक सेंसर रीडिंग आपात स्थिति को नकार नहीं सकती।"),
        ]
    else:
        sections = [
            ("What to do now", "This may be an emergency. Call your local emergency service now (112 in India). Do not wait for this chat or another sensor reading. If safe, ask someone nearby to stay with you."),
            ("Limitations", "This chat cannot call emergency services. A normal or experimental sensor reading cannot rule out an emergency."),
        ]
    return _rule_result(
        answer_type="emergency",
        rule_id="urgent_symptom",
        sections=sections,
        sources=["Your current message", "Deterministic emergency-symptom safety rules"],
        context_summary=summarize_patient_context({}, datetime.now(timezone.utc)),
    )


def question_needs_patient_context(question: str) -> bool:
    """Limit per-message data access to questions about symptoms or readings."""
    text = (question or "").lower()
    relevant_terms = (
        "sensor", "reading", "readings", "pulse", "heart rate", "oxygen", "spo2", "sp02",
        "ir count", "red count", "estimate", "measurement", "motion", "dizzy", "dizziness",
        "lightheaded", "light-headed", "symptom", "pain", "breath", "faint", "weakness",
        "confusion", "bleeding", "fever", "cough", "nausea", "चक्कर", "दर्द", "लक्षण",
    )
    return any(term in text for term in relevant_terms)


def _sensor_observation(summary: Dict[str, Any], language: str) -> tuple[str, str, List[str]]:
    recorded = summary.get("recorded_measurements") or []
    raw_sample = summary.get("latest_raw_sample") or {}
    estimate = summary.get("experimental_estimates") or {}
    freshness = summary.get("sensor_freshness", "no_data")
    sources: List[str] = []
    observations: List[str] = []
    if freshness == "unavailable":
        observations.append("Recent sensor sources could not be loaded, so no measurement is being inferred.")
    elif freshness in ("no_data", "simulated_only"):
        observations.append("No sensor readings are available in the recent 7-day window." if language != "hi" else "पिछले 7 दिनों में कोई सेंसर रीडिंग उपलब्ध नहीं है।")
    else:
        age = summary.get("sensor_age_minutes")
        freshness_text = {
            "simulated_only": "simulated entries only; no live measurement is available",
            "unavailable": "unavailable because recent sensor sources could not be loaded",
            "fresh": "fresh (within 10 minutes)",
            "stale": "stale (older than 10 minutes)",
        }.get(freshness, "unknown")
        if language == "hi" and freshness != "simulated_only":
            freshness_text = "ताज़ा (10 मिनट के भीतर)" if freshness == "fresh" else "पुराना (10 मिनट से अधिक पुराना)"
        observations.append(f"The latest sensor data is {freshness_text}{f' and is about {age:g} minutes old' if age is not None else ''}.")
        sources.append("Recent patient-scoped sensor records")

    for reading in recorded:
        quality_status = reading.get("quality", "").lower()
        if quality_status == "simulated":
            continue
        value = reading.get("value")
        if value is not None:
            validity_note = "; excluded because this record is marked Invalid" if quality_status == "invalid" else ""
            observations.append(f"Recorded {reading.get('measurement_type')}: {value:g} {reading.get('unit')} (quality: {reading.get('quality')}; measured {reading.get('measured_at')}{validity_note}).")
    if recorded:
        sources.append("sensor_readings quality labels")

    if estimate:
        quality = estimate.get("quality") or "Unavailable"
        if estimate.get("pulse_bpm") is not None:
            observations.append(f"Experimental pulse estimate: {estimate['pulse_bpm']:g} BPM (not clinically validated).")
        if estimate.get("spo2_percent") is not None:
            observations.append(f"Experimental SpO₂ estimate: {estimate['spo2_percent']:g}% (not clinically validated).")
        if estimate.get("pulse_bpm") is None and estimate.get("spo2_percent") is None:
            quality_messages = {
                "No_Contact": "The latest PPG window was marked No Contact; the algorithm did not provide a usable estimate.",
                "Motion_Affected": "The latest PPG window was marked Motion Affected; movement limited the estimate.",
                "Poor_Signal": "The latest PPG window was marked Poor Signal; no usable estimate was stored.",
                "Partial_Estimate": "The latest PPG window contains only a partial estimate.",
            }
            observations.append(quality_messages.get(quality, "No experimental pulse or SpO₂ estimate is available in the latest PPG window."))
        observations.append(f"PPG quality status: {quality}; measured {estimate.get('measured_at')}.")
        if raw_sample:
            observations.append(
                "Separate raw device values: "
                f"IR {raw_sample.get('ir_count')}, RED {raw_sample.get('red_count')}; "
                f"accelerometer axes X {raw_sample.get('accel_x_raw')}, Y {raw_sample.get('accel_y_raw')}, Z {raw_sample.get('accel_z_raw')} (raw counts, not BPM or SpO₂)."
            )
            motion_range = estimate.get("motion_range_raw") or {}
            if any(value is not None for value in motion_range.values()):
                observations.append(
                    "Motion range recorded by the PPG quality check: "
                    f"X {motion_range.get('x')}, Y {motion_range.get('y')}, Z {motion_range.get('z')} raw counts."
                )
        sources.append("Raw device PPG window and its quality status")

    ranges = summary.get("observed_ranges") or {}
    for kind, observed in ranges.items():
        if observed.get("count", 0) >= 3:
            observations.append(f"Across {observed['count']} Good {kind} records in the recent window, recorded values ranged from {observed['min']:g} to {observed['max']:g}; this range alone is not a clinical trend or assessment.")
    return " ".join(observations), freshness, sources


def rule_based_guidance(
    question: str,
    context: Dict[str, Any],
    language: str = "en",
    now: Optional[datetime] = None,
) -> Optional[Dict[str, Any]]:
    """Answer supported symptom/sensor/wellness intents with explicit reasoning."""
    language = "hi" if language == "hi" else "en"
    direct_emergency = urgent_guidance_for_question(question, language)
    if direct_emergency:
        return direct_emergency

    now = _as_utc(now or datetime.now(timezone.utc)) or datetime.now(timezone.utc)
    summary = summarize_patient_context(context, now)
    recent_symptoms = [
        row for row in context.get("symptoms", [])
        if _within_window(row.get("reported_at"), now)
    ]
    recent_emergency = False
    for row in recent_symptoms:
        symptom_age = _minutes_old(row.get("reported_at"), now)
        if symptom_age is not None and symptom_age <= 24 * 60 and (
            bool(row.get("emergency_keyword_hit"))
            or _has_urgent_symptom(str(row.get("symptom_text") or ""))
        ):
            recent_emergency = True
            break
    if recent_emergency:
        if language == "hi":
            sections = [
                ("आपकी हाल की जानकारी", "हाल की लक्षण रिपोर्ट में संभावित आपात संकेत दर्ज है।"),
                ("अभी क्या करें", "यदि यह लक्षण अभी हो रहा है, स्थानीय आपातकालीन सेवा को तुरंत कॉल करें (भारत में 112)। यदि लक्षण समाप्त हो गया है, तब भी अपनी केयर टीम से तुरंत संपर्क करें।"),
                ("सीमाएँ", "चैट या सेंसर रीडिंग आपात स्थिति को नकार नहीं सकती।"),
            ]
        else:
            sections = [
                ("Recent symptom context", "A recent symptom check-in includes a possible emergency warning sign."),
                ("What to do", "If this symptom is happening now, call local emergency services immediately (112 in India). If it has stopped, contact your care team promptly."),
                ("Limitations", "Chat and sensor readings cannot rule out an emergency."),
            ]
        return _rule_result(
            answer_type="emergency",
            rule_id="recent_urgent_symptom",
            sections=sections,
            sources=["Your symptom check-in from the last 24 hours", "Deterministic emergency-symptom safety rules"],
            context_summary=summary,
        )

    # Medication safety stays with the existing Policy Guard / Papers Agent.
    if is_dose_change_question(question):
        return None

    q = question.lower()
    dizzy = any(term in q for term in ("dizzy", "dizziness", "lightheaded", "light-headed", "चक्कर"))
    sleep = any(term in q for term in ("sleep", "insomnia", "can't sleep", "poor sleep", "नींद"))
    oxygen = any(term in q for term in ("spo2", "sp02", "oxygen", "blood oxygen"))
    sensor = any(term in q for term in ("sensor", "reading", "readings", "pulse", "heart rate", "ir count", "red count", "estimate", "measurement", "motion"))
    availability_question = any(term in q for term in ("unavailable", "missing", "why", "not showing", "no reading", "can't see", "cannot see"))

    if dizzy:
        if language == "hi":
            sections = [
                ("क्या देखा गया", "आपने चक्कर या हल्कापन महसूस होने के बारे में पूछा है।"),
                ("अगला सुरक्षित कदम", "अभी बैठें या लेटें और जब तक ठीक महसूस न हो, अकेले चलने या गाड़ी चलाने से बचें। यदि यह नया, लगातार या बिगड़ता लक्षण है, अपनी केयर टीम से संपर्क करें।"),
                ("तुरंत मदद कब लें", "बेहोशी, सीने में दर्द, सांस लेने में कठिनाई, अचानक भ्रम, कमजोरी या तेज रक्तस्राव हो तो तुरंत आपातकालीन सेवा को कॉल करें (भारत में 112)।"),
                ("सीमाएँ", "सेंसर डेटा कारण नहीं बता सकता और प्रयोगात्मक रीडिंग चिकित्सकीय रूप से मान्य नहीं हैं।"),
            ]
        else:
            latest = recent_symptoms[0] if recent_symptoms else None
            observed = "You mentioned dizziness in a recent symptom check-in." if latest else "You asked about dizziness; I do not infer a cause from sensor data."
            sections = [
                ("What was observed", observed),
                ("Why this guidance", "Dizziness can have many causes; this prototype cannot determine which one applies."),
                ("Next safe steps", "Sit or lie down somewhere safe, and avoid walking alone or driving until you feel steady. Contact your care team if this is new, persistent, or worsening."),
                ("Seek urgent help", "Call local emergency services now (112 in India) for fainting, chest pain, trouble breathing, sudden confusion, one-sided weakness, or severe bleeding."),
                ("Limitations", "Sensor data cannot identify a cause, and experimental readings are not clinically validated."),
            ]
        sources = ["Your current question"]
        if recent_symptoms:
            sources.append("Your recent symptom check-ins")
        if summary.get("experimental_estimates"):
            sources.append("Recent device data availability only; not used to diagnose dizziness")
        return _rule_result(answer_type="structured", rule_id="dizziness_support", sections=sections, sources=sources, context_summary=summary)

    if sleep:
        if language == "hi":
            sections = [
                ("सामान्य जानकारी", "नियमित सोने-जागने का समय, शांत और अंधेरा कमरा, और सोने से पहले आरामदायक दिनचर्या मददगार हो सकती है।"),
                ("अगला कदम", "यदि नींद की समस्या बनी रहती है या आपकी रिकवरी प्रभावित होती है, अपनी केयर टीम से बात करें।"),
                ("सीमाएँ", "यह सामान्य शिक्षा है, व्यक्तिगत उपचार योजना नहीं। दवा बदलने से पहले डॉक्टर से पूछें।"),
            ]
        else:
            sections = [
                ("General education", "A steady sleep and wake time, a quiet dark room, and a calming routine before bed may support sleep."),
                ("Next step", "If sleep problems persist or affect your recovery, discuss them with your care team."),
                ("Limitations", "This is general education, not an individualized treatment plan. Ask your clinician before changing medicines."),
            ]
        return _rule_result(answer_type="structured", rule_id="sleep_education", sections=sections, sources=["Your question", "General, non-personalized wellness guidance"], context_summary=summary)

    if sensor or oxygen:
        observation, freshness, sources = _sensor_observation(summary, language)
        estimates = summary.get("experimental_estimates") or {}
        if freshness in ("no_data", "simulated_only"):
            next_step = "Check that the device is being worn and connected, then repeat only when you feel well. Do not use a missing reading to decide that you are safe." if language != "hi" else "डिवाइस का संपर्क और कनेक्शन जाँचें; ठीक महसूस होने पर ही दोबारा मापें। रीडिंग न होना सुरक्षित होने का प्रमाण नहीं है।"
        elif freshness == "unavailable":
            next_step = "Try refreshing later. If you have symptoms or health concerns, contact your care team rather than relying on this unavailable data." if language != "hi" else "बाद में फिर रीफ़्रेश करें। लक्षण या स्वास्थ्य चिंता हो तो अनुपलब्ध डेटा पर निर्भर न रहें—केयर टीम से संपर्क करें।"
        elif freshness == "stale":
            next_step = "The latest data is stale. Check the device connection and repeat a measurement if you feel well; contact your care team if you have symptoms." if language != "hi" else "नवीनतम डेटा पुराना है। कनेक्शन जाँचें और ठीक महसूस होने पर माप दोहराएँ; लक्षण हों तो केयर टीम से संपर्क करें।"
        elif estimates and estimates.get("quality") == "Motion_Affected":
            next_step = "If you feel well, rest your hand and remain still before repeating the measurement." if language != "hi" else "यदि आप ठीक महसूस कर रहे हैं, हाथ को आराम दें और स्थिर रहकर माप दोहराएँ।"
        elif estimates and estimates.get("quality") == "No_Contact":
            next_step = "If you feel well, reposition your finger so it rests comfortably on the sensor, then repeat the measurement." if language != "hi" else "यदि आप ठीक महसूस कर रहे हैं, उंगली को सेंसर पर आराम से रखें और माप दोहराएँ।"
        else:
            next_step = "Use readings only as a prototype display. If a value seems unexpected, check placement and signal quality; ask your care team about health concerns." if language != "hi" else "रीडिंग को केवल प्रोटोटाइप जानकारी मानें। मान असामान्य लगे तो सेंसर की स्थिति और गुणवत्ता जाँचें; स्वास्थ्य संबंधी चिंता पर केयर टीम से बात करें।"
        if freshness == "unavailable":
            why = "The recent sensor records could not be loaded, so I cannot tell whether an estimate exists." if language != "hi" else "हाल के सेंसर रिकॉर्ड लोड नहीं हो सके, इसलिए अनुमान उपलब्ध है या नहीं यह नहीं बताया जा सकता।"
        elif availability_question and oxygen and estimates.get("spo2_percent") is None and freshness != "no_data":
            why = "No usable experimental SpO₂ estimate was stored for the latest window. The quality status above explains the recorded limitation, if available." if language != "hi" else "नवीनतम विंडो में उपयोग योग्य प्रयोगात्मक SpO₂ अनुमान संग्रहीत नहीं हुआ। उपलब्ध होने पर ऊपर गुणवत्ता स्थिति कारण बताती है।"
        else:
            why = "The response uses only recent records for your authenticated account and keeps recorded measurements separate from experimental PPG estimates." if language != "hi" else "यह उत्तर केवल आपके प्रमाणित खाते की हाल की रीडिंग का उपयोग करता है और दर्ज मापों को प्रयोगात्मक PPG अनुमान से अलग रखता है।"
        limitations = "These records do not diagnose a condition. PPG pulse/SpO₂ estimates are experimental, quality- and motion-sensitive, and a reassuring value cannot rule out an emergency." if language != "hi" else "ये रिकॉर्ड बीमारी का निदान नहीं करते। PPG पल्स/SpO₂ अनुमान प्रयोगात्मक हैं और गुणवत्ता/गतिविधि से प्रभावित हो सकते हैं; सामान्य मान आपात स्थिति को नकार नहीं सकता।"
        sections = [
            ("What was observed", observation or "No usable measurement was available."),
            ("Why this matters", why),
            ("Next step", next_step),
            ("Limitations", limitations),
            ("When to seek help", "If you have chest pain, severe trouble breathing, fainting, sudden confusion, one-sided weakness, or severe bleeding, seek emergency help now rather than waiting for a reading." if language != "hi" else "सीने में दर्द, गंभीर सांस की तकलीफ, बेहोशी, अचानक भ्रम, एक तरफ कमजोरी या तेज रक्तस्राव हो तो रीडिंग की प्रतीक्षा न करें—तुरंत आपातकालीन सहायता लें।"),
        ]
        if not sources:
            sources = ["Your question", "No recent sensor rows were available"]
        return _rule_result(answer_type="structured", rule_id="sensor_context", sections=sections, sources=sources, context_summary=summary)

    return None


def safe_abstention(question: str, context: Dict[str, Any], language: str = "en") -> Dict[str, Any]:
    """Useful deterministic fallback when document retrieval/LLM has no safe answer."""
    language = "hi" if language == "hi" else "en"
    summary = summarize_patient_context(context)
    if language == "hi":
        sections = [
            ("मैं क्या बता सकता हूँ", "मुझे आपके प्रश्न के लिए पर्याप्त सत्यापित जानकारी नहीं मिली, इसलिए मैं अनुमान नहीं लगाऊँगा।"),
            ("अगला कदम", "अपने प्रश्न को लक्षण, हाल की रीडिंग, नींद या अपने डिस्चार्ज/केयर प्लान के किसी खास निर्देश के बारे में स्पष्ट करें, या अपनी केयर टीम से पूछें।"),
            ("सीमाएँ", "यह प्रोटोटाइप निदान या दवा की खुराक तय नहीं करता।"),
        ]
    else:
        sections = [
            ("What I can say", "I could not find enough verified information to answer this safely, so I will not guess."),
            ("Next step", "Ask about a symptom, a recent reading, sleep, or a specific instruction in your discharge or care plan, or contact your care team."),
            ("Limitations", "This prototype does not diagnose or decide medication doses."),
        ]
    return _rule_result(
        answer_type="not_found",
        rule_id="safe_abstention",
        sections=sections,
        sources=["Your current question", "Care Guide safety and evidence rules"],
        context_summary=summary,
    )
