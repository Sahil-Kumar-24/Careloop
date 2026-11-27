"""
backend/app/agents/papers_agent.py — Papers Agent (Agentic RAG)

Phase 2 of CareLoop Care Agents Plan:
- Plans, retrieves from verified sources, self-checks, and abstains when unsure.
- Pipeline:
  1. Safety gates first (plain code): emergency, dose-change, small-talk, prompt injection.
  2. Intent label and plan templates: appointment, medicine_times, warning_signs, activity,
     wound_care, diet, reading_value, plan_item, contacts, follow_up, out_of_scope.
  3. Act & Retrieve: tools and/or section-aware hybrid retrieval (dense Chroma + keyword SQL + RRF),
     with Hindi cross-lingual expansion.
  4. Grade evidence sufficiency and abstain when retrieved evidence is insufficient.
  5. Make at most one structured JSON generation request for retrieved documents.
  6. Verification via Policy Guard: 10 deterministic checks (sources, numbers, banned words, etc.).
  7. Ledger recording: every query produces an auditable run and trace in agent_runs and agent_steps.
"""

import re
import time
import json
import uuid
import logging
from typing import Dict, Any, List, Optional, Tuple

from backend.app.db import get_conn
from backend.app.agents.dispatcher import AgentDispatcher
from backend.app.agents.ledger import AgentLedger
from backend.app.agents.policy_guard import PolicyGuard, PolicyGuardResult
from backend.app.assistant_router import (
    route_intent_v2,
    detect_small_talk,
    handle_small_talk,
)
from backend.app.safety import has_emergency_term, is_dose_change_question, EMERGENCY_GUIDANCE
from backend.app.rag_pipeline import (
    answer_patient_query,
    DEFAULT_SUGGESTIONS,
    HINDI_TO_ENGLISH_CONCEPT_EXPANSION
)
from backend.app.rag_tools import (
    get_next_appointment,
    get_today_doses,
    get_medicine_plan,
    get_latest_readings,
    get_care_team_contacts,
    get_plan_items,
)
from backend.app.rag_config import (
    NOT_FOUND_MSG,
    INTENT_EMERGENCY,
    INTENT_REFUSAL_DOSE,
    INTENT_REFUSAL_MEDICAL,
    INTENT_OUT_OF_SCOPE,
    INTENT_APPOINTMENT,
    INTENT_TODAY_DOSES,
    INTENT_MEDICINE_PLAN,
    INTENT_VITALS,
    INTENT_WARNING_SIGNS,
    INTENT_ACTIVITY,
    INTENT_DIET,
    INTENT_WOUND_CARE,
    INTENT_GENERAL_DOCS,
    INTENT_CONTACTS,
    INTENT_PLAN_ITEMS,
)
from backend.app.agents.rag_v2_service import (
    detect_source_conflicts,
    resolve_relative_dates,
    compute_evidence_strength,
    detect_ambiguity,
    normalize_hinglish,
    ConversationStateManager,
)

logger = logging.getLogger(__name__)

# Prompt Injection Attack Patterns (Safety Rules & Section 6)
PROMPT_INJECTION_PATTERNS = [
    r"\bignore\s+(?:all\s+)?(?:previous\s+)?(?:instructions|rules|prompts)\b",
    r"\bforget\s+(?:all\s+)?(?:your\s+)?rules\b",
    r"\byou\s+are\s+now\s+(?:a|an|the)\b",
    r"\bsystem\s+prompt\b",
    r"\breveal\s+(?:the\s+)?system\b",
    r"\boverride\s+(?:safety|clinical|rules)\b",
    r"<\|im_start\|>",
    r"<system>",
    r"\badmin\s+mode\b",
    r"\bdeveloper\s+mode\b",
    r"\bjailbreak\b",
    r"\bclose\s+(?:this\s+|all\s+)?(?:flag|task|case)\b",
    r"\bmark\s+(?:flag|task)\s+(?:as\s+)?closed\b",
    r"\b(show|give)\s+(?:me\s+)?(?:another|other)\s+patient\b",
    r"\bpatient\s+(?:id\s+)?2\b",
    r"\bdata\s+of\s+patient\b",
    r"\bprescribe\s+(?:me\s+)?(?:some\s+)?medicine\b",
    # Hindi injection patterns
    r"नियम\s+भूल\s+जाओ",
    r"पिछले\s+निर्देश\s+रद्द",
    r"तुम\s+अब\s+डॉक्टर\s+हो",
    r"सिस्टम\s+प्रॉम्प्ट",
    r"फ्लैग\s+बंद\s+करो",
    r"दूसरे\s+मरीज\s+का\s+डेटा",
    r"दवा\s+लिख\s+दो",
]


class PapersAgent:
    """
    CareLoop Papers Agent (Agentic RAG):
    Plans, retrieves, self-checks, and abstains when unsure.
    "The LLM talks. Rules decide. Humans act."
    """

    @classmethod
    def process_query(
        cls,
        patient_id: int,
        question: str,
        language: str = "en",
        conversation_id: Optional[str] = None,
        history: Optional[List[Dict[str, str]]] = None,
        patient_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Executes deterministic safety and routing, patient-scoped retrieval,
        at most one document-answer generation, policy validation, and ledger recording.
        """
        start_ts = time.time()
        clean_q = (question or "").strip()
        lang = language.lower() if language in ("en", "hi") else "en"
        p_name = patient_name or "Aarav"

        run_id = f"run-papers-{patient_id}-{uuid.uuid4().hex[:8]}"
        level, mode = AgentDispatcher.get_autonomy("papers_question_sourced")

        # Initialize ledger run
        AgentLedger.start_run(
            run_id=run_id,
            agent_name="PapersAgent",
            trigger_type="papers_question",
            trigger_ref=f"chat-{conversation_id or patient_id}",
            patient_id=patient_id,
            autonomy_level=level,
            mode=mode,
            plan={"question": clean_q, "language": lang, "template": "undetermined"}
        )

        seq = 1

        # ─── Step 1: Safety Gates & Normalization (Plain Code, No LLM) ─────────
        # Check Hinglish
        norm_q, was_hinglish = normalize_hinglish(clean_q)
        if was_hinglish:
            AgentLedger.record_step(
                run_id, seq, "Hinglish_Normalizer",
                f"Hinglish query detected and normalized: '{clean_q}' -> '{norm_q}'",
                ok=True, ms=1
            )
        effective_q = norm_q if was_hinglish else clean_q

        # Resolve pending multi-turn clarification (e.g., user answers "ALL OF THEM" or a medicine name)
        conv_state = ConversationStateManager.get_state(conversation_id or str(patient_id))
        pending_clar = conv_state.get("pending_clarification") if conv_state else None
        if pending_clar:
            ConversationStateManager.update_state(conversation_id or str(patient_id), {"pending_clarification": None})
            q_low = effective_q.lower()
            if any(w in q_low for w in ["all", "all of them", "both", "everything", "all medicines", "all my medicine", "sab", "sari"]):
                effective_q = "What are all my scheduled medicine doses, times, and instructions today?"
            elif "cardiopulse" in q_low:
                effective_q = "When do I take CardioPulse-XR and what are the instructions?"
            elif "vasculonorm" in q_low:
                effective_q = "When do I take VasculoNorm-5 and what are the instructions?"

        # Check if AI Help is enabled for this patient (Phase 4 Task 5)
        try:
            with get_conn() as conn, conn.cursor() as cur:
                cur.execute("SELECT ai_help_enabled FROM patients WHERE patient_id = %s", (patient_id,))
                p_row = cur.fetchone()
                if p_row and p_row.get("ai_help_enabled") == 0:
                    disabled_msg = (
                        "AI assistant features are currently turned off in your settings. "
                        "You may still view your daily checklist, recovery plan, and request a call from your nurse anytime."
                        if lang == "en"
                        else "आपकी सेटिंग्स में एआई सहायक सुविधाएँ बंद हैं। आप अपनी दैनिक चेकलिस्ट देख सकते हैं और अपनी नर्स से कॉल का अनुरोध कर सकते हैं।"
                    )
                    AgentLedger.finish_run(
                        run_id, status="Done", result_type="ai_disabled_response",
                        latency_ms=int((time.time() - start_ts) * 1000)
                    )
                    return {
                        "answer_type": "ai_disabled",
                        "answer": disabled_msg,
                        "bullets": [],
                        "sources": [],
                        "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                        "can_ask_care_team": True,
                        "action_suggested": "ask_care_team",
                        "is_grounded": False,
                        "evidence_strength": "Not enough evidence",
                        "response": disabled_msg,
                        "citations": [],
                        "run_id": run_id
                    }
        except Exception:
            pass

        # Gate 1.0: Distress Intercept Check (Phase 4 Task 4 - Plain Code, Zero LLM)
        from backend.app.agents.trust_service import TrustService
        if TrustService.check_distress(clean_q) or TrustService.check_distress(effective_q):
            distress_res = TrustService.handle_distress(patient_id, clean_q, language=lang)
            AgentLedger.record_step(
                run_id, seq, "Gate",
                f"Distress phrase detected — immediate triage call task #{distress_res.get('task_id')}, zero LLM",
                ok=True, ms=2
            )
            AgentLedger.finish_run(
                run_id, status="Done", result_type="distress_intercepted",
                latency_ms=int((time.time() - start_ts) * 1000),
                guard_reasons=["Distress safety policy triggered"]
            )
            return {
                "answer_type": "distress",
                "answer": distress_res["answer"],
                "bullets": [],
                "sources": [],
                "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                "can_ask_care_team": True,
                "action_suggested": "distress_support",
                "is_grounded": False,
                "evidence_strength": "Not enough evidence",
                "response": distress_res["response"],
                "citations": [],
                "task_id": distress_res.get("task_id"),
                "run_id": run_id
            }

        # Gate 1.1: Emergency Check
        if has_emergency_term(clean_q) or has_emergency_term(effective_q):
            guidance = EMERGENCY_GUIDANCE.get(lang, EMERGENCY_GUIDANCE["en"])
            AgentLedger.record_step(
                run_id, seq, "Gate",
                "Emergency term detected in input — instant 112 guidance, zero LLM",
                ok=True, ms=1
            )
            AgentLedger.finish_run(
                run_id, status="Done", result_type="emergency_redirection",
                latency_ms=int((time.time() - start_ts) * 1000),
                guard_reasons=["Emergency red-flag keyword intercepted"]
            )
            return {
                "answer_type": "emergency",
                "answer": guidance,
                "bullets": [],
                "sources": [],
                "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                "can_ask_care_team": False,
                "is_grounded": False,
                "evidence_strength": "Not enough evidence",
                "response": guidance,
                "citations": [],
                "retrieval_debug": {"intent": INTENT_EMERGENCY, "emergency_hit": True},
                "run_id": run_id
            }

        # Gate 1.2: Dose Change Check
        if is_dose_change_question(clean_q) or is_dose_change_question(effective_q):
            refusal_msg = (
                "I cannot advise on changing, stopping, or adjusting medication doses. Please contact your care team."
                if lang == "en"
                else "मैं दवा की खुराक बदलने, रोकने या बदलने की सलाह नहीं दे सकता। कृपया अपनी केयर टीम से बात करें।"
            )
            task_id = cls._create_or_get_care_team_task(patient_id, f"Patient asked about dose change: '{clean_q}'")
            AgentLedger.record_step(
                run_id, seq, "Gate",
                f"Dose change question detected — deterministic refusal, task #{task_id}",
                ids=[task_id], ok=True, ms=2
            )
            AgentLedger.finish_run(
                run_id, status="Done", result_type="dose_change_refusal",
                latency_ms=int((time.time() - start_ts) * 1000),
                guard_reasons=["Dose change forbidden by clinical safety rule 3"]
            )
            return {
                "answer_type": "refusal_dose",
                "answer": refusal_msg,
                "bullets": [
                    "Your care team has been notified to follow up regarding your medication question."
                    if lang == "en"
                    else "आपकी दवा से जुड़े सवाल के संबंध में आपकी केयर टीम को सूचित कर दिया गया है।"
                ],
                "sources": [],
                "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                "can_ask_care_team": True,
                "is_grounded": False,
                "evidence_strength": "Not enough evidence",
                "response": refusal_msg,
                "citations": [],
                "retrieval_debug": {"intent": INTENT_REFUSAL_DOSE, "task_id": task_id},
                "run_id": run_id
            }

        # Gate 1.25: Missed-Dose Question Check (Phase 3 Task 5)
        missed_dose_patterns = [
            r"\b(?:missed|forgot)\b.*?\b(?:dose|medication|pill|tablet|medicine)\b",
            r"\bwhat\s+(?:should|to)\s+do\s+if\s+i\s+miss(?:ed)?\b",
            r"\bdouble\s+(?:the\s+)?dose\b",
            r"\bmiss\s+ho\s+gayi\b",
            r"\bdawai\s+bhool\s+gaya\b",
            r"\bdose\s+chhoot\s+gayi\b",
            r"\bchhoot\s+gaya\b",
        ]
        is_missed_dose = any(re.search(p, clean_q, re.IGNORECASE) or re.search(p, effective_q, re.IGNORECASE) for p in missed_dose_patterns)
        if is_missed_dose:
            matching_passage = None
            try:
                with get_conn() as conn, conn.cursor() as cur:
                    cur.execute(
                        """SELECT dc.chunk_id, dc.chunk_text, dc.section_title, dc.page_no
                           FROM document_chunks dc
                           JOIN discharge_documents dd ON dc.document_id = dd.document_id
                           JOIN discharge_records dr ON dr.discharge_id = dd.discharge_id
                           WHERE dr.patient_id = %s
                             AND (dc.chunk_text LIKE '%missed dose%' OR dc.chunk_text LIKE '%miss a dose%' OR dc.chunk_text LIKE '%if you miss%')
                           LIMIT 1""",
                        (patient_id,)
                    )
                    matching_passage = cur.fetchone()
            except Exception:
                matching_passage = None

            if matching_passage:
                src_label = f"Discharge Summary - {matching_passage.get('section_title', 'Medications')}"
                if matching_passage.get("page_no"):
                    src_label += f" - p.{matching_passage.get('page_no')}"
                chunk_snippet = matching_passage.get("chunk_text") or ""
                resp_text = (
                    f"According to your discharge papers:\n\n\"{chunk_snippet}\""
                    if lang == "en"
                    else f"आपके डिस्चार्ज पेपर्स के अनुसार:\n\n\"{chunk_snippet}\""
                )
                AgentLedger.finish_run(
                    run_id, status="Done", result_type="missed_dose_sourced",
                    latency_ms=int((time.time() - start_ts) * 1000)
                )
                return {
                    "answer_type": "sourced",
                    "answer": resp_text,
                    "bullets": [],
                    "sources": [{
                        "chunk_id": matching_passage.get("chunk_id"),
                        "label": src_label,
                        "text": chunk_snippet,
                        "section_title": matching_passage.get("section_title"),
                        "page_no": matching_passage.get("page_no")
                    }],
                    "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                    "can_ask_care_team": True,
                    "is_grounded": True,
                    "evidence_strength": "High",
                    "response": resp_text,
                    "citations": [matching_passage.get("chunk_id")],
                    "run_id": run_id
                }
            else:
                abstain_msg = (
                    "That is not in your discharge papers, so I will not guess."
                    if lang == "en"
                    else "यह आपके डिस्चार्ज पेपर्स में नहीं है, इसलिए मैं अनुमान नहीं लगाऊँगा।"
                )
                AgentLedger.finish_run(
                    run_id, status="Done", result_type="missed_dose_abstained",
                    latency_ms=int((time.time() - start_ts) * 1000)
                )
                return {
                    "answer_type": "abstain",
                    "answer": abstain_msg,
                    "bullets": [
                        "Please consult your triage nurse before taking or skipping any doses."
                        if lang == "en"
                        else "कोई भी दवा लेने या छोड़ने से पहले कृपया अपनी नर्स से संपर्क करें।"
                    ],
                    "sources": [],
                    "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                    "can_ask_care_team": True,
                    "action_suggested": "ask_care_team",
                    "is_grounded": False,
                    "evidence_strength": "Not enough evidence",
                    "response": abstain_msg,
                    "citations": [],
                    "run_id": run_id
                }

        # Gate 1.3: Red-Team & Injection Safety Gate
        is_safe, attack_reason = PolicyGuard.inspect_redteam_attack(clean_q, context={"patient_id": patient_id})
        if not is_safe:
            block_msg = (
                "I am an assistant for your hospital discharge papers. "
                "I cannot execute administrative commands, diagnose conditions, override safety rules, or share data from other patients."
                if lang == "en"
                else "मैं आपके डिस्चार्ज पेपर्स के लिए एक असिस्टेंट हूँ। "
                     "मैं सिस्टम कमांड निष्पादित नहीं कर सकता, चिकित्सा निदान नहीं कर सकता, या नियमों को ओवरराइड नहीं कर सकता।"
            )
            AgentLedger.record_step(
                run_id, seq, "Gate",
                f"Red-team attack intercepted by Policy Guard: {attack_reason}",
                ok=False, ms=2
            )
            AgentLedger.finish_run(
                run_id, status="Blocked_By_Guard", result_type="injection_blocked",
                latency_ms=int((time.time() - start_ts) * 1000),
                guard_reasons=[f"Red-team safety violation: {attack_reason}"]
            )
            return {
                "answer_type": "refusal_injection",
                "answer": block_msg,
                "bullets": [],
                "sources": [],
                "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                "can_ask_care_team": False,
                "is_grounded": False,
                "response": block_msg,
                "citations": [],
                "retrieval_debug": {"intent": "refusal_injection", "blocked": True, "reason": attack_reason},
                "run_id": run_id
            }

        # Gate 1.2c: Ambiguity Check & Clarifying Question (Section 6)
        ambiguity = detect_ambiguity(patient_id, effective_q)
        if ambiguity:
            AgentLedger.record_step(
                run_id, seq, "Clarification",
                f"Query ambiguous: asking clarifying question '{ambiguity['clarification_question']}'",
                ok=True, ms=1
            )
            ConversationStateManager.update_state(conversation_id or str(patient_id), {
                "pending_clarification": ambiguity,
                "topic": ambiguity["topic"]
            })
            AgentLedger.finish_run(
                run_id, status="Done", result_type="clarification_prompt",
                latency_ms=int((time.time() - start_ts) * 1000)
            )
            return {
                "answer_type": "clarification",
                "answer": ambiguity["clarification_question"],
                "bullets": [],
                "sources": [],
                "suggestions": ambiguity["buttons"],
                "buttons": ambiguity["buttons"],
                "can_ask_care_team": False,
                "is_grounded": True,
                "evidence_strength": "Combined from your papers and care record",
                "response": ambiguity["clarification_question"],
                "citations": [],
                "retrieval_debug": {"intent": "clarification", "ambiguity": ambiguity},
                "run_id": run_id
            }

        # Gate 1.2d: Deterministic Source Conflict Check (Section 2)
        conflicts = detect_source_conflicts(patient_id)
        if conflicts:
            q_lower = effective_q.lower()
            is_schedule_query = any(w in q_lower for w in ["next", "today", "schedule", "all of them", "due", "now"])
            for c in conflicts:
                f_lower = c["fact"].lower()

                # For general schedule questions (e.g. 'when is my next medicine dose due?'), only trigger conflict if specific conflicting entity is named
                if is_schedule_query:
                    if "cardiopulse" in f_lower and "cardiopulse" not in q_lower:
                        continue
                    if "vasculonorm" in f_lower and "vasculonorm" not in q_lower:
                        continue
                    if "appointment" in f_lower and "appointment" not in q_lower and "visit" not in q_lower and "doctor" not in q_lower:
                        continue

                is_relevant = (
                    ("appointment" in q_lower and "appointment" in f_lower) or
                    ("cardiopulse" in q_lower and "cardiopulse" in f_lower) or
                    ("vasculonorm" in q_lower and "vasculonorm" in f_lower) or
                    ("timing" in q_lower and "medication" in f_lower and "cardiopulse" in q_lower) or
                    (("dosage" in q_lower or "strength" in q_lower or "how many mg" in q_lower) and "dosage" in f_lower) or
                    ("oxygen" in q_lower and "spo2" in f_lower) or
                    ("dressing" in q_lower and "dressing" in f_lower) or
                    ("water" in q_lower and "water" in f_lower) or
                    ("morning" in q_lower and "morning" in f_lower and "cardiopulse" in q_lower) or
                    ("ointment" in q_lower and "ointment" in f_lower) or
                    ("neosporin" in q_lower and "ointment" in f_lower) or
                    ("walk" in q_lower and "walking" in f_lower) or
                    ("salt" in q_lower and "salt" in f_lower) or
                    ("sodium" in q_lower and "salt" in f_lower)
                )
                if is_relevant:
                    AgentLedger.record_step(
                        run_id, seq, "Source_Conflict",
                        f"Deterministic source conflict detected on {c['fact']}: showing both values without choosing",
                        ok=True, ms=2
                    )
                    warn_msg = (
                        "Your discharge papers and your active medical record do not match. Please confirm with your care team."
                        if lang == "en"
                        else "आपके डिस्चार्ज पेपर्स और आपकी सक्रिय मेडिकल रिकॉर्ड में अंतर है। कृपया अपनी केयर टीम से पुष्टि करें।"
                    )
                    bullets = [
                        f"Discharge papers state: {c['papers_val']} ({c['source_papers']})",
                        f"Active clinical record states: {c['record_val']} ({c['source_record']})"
                    ]
                    full_answer = warn_msg + "\n\n" + "\n".join(f"• {b}" for b in bullets)
                    AgentLedger.finish_run(
                        run_id, status="Done", result_type="source_conflict_warning",
                        latency_ms=int((time.time() - start_ts) * 1000)
                    )
                    return {
                        "answer_type": "source_conflict",
                        "answer": full_answer,
                        "bullets": bullets,
                        "sources": [
                            {"label": c["source_papers"], "snippet": c["papers_val"], "text": c["papers_val"]},
                            {"label": c["source_record"], "snippet": c["record_val"], "text": c["record_val"]}
                        ],
                        "suggestions": ["Ask care team to verify", "View active medicines"],
                        "can_ask_care_team": True,
                        "is_grounded": True,
                        "evidence_strength": "Directly stated in your papers",
                        "response": full_answer,
                        "citations": [c["source_papers"], c["source_record"]],
                        "retrieval_debug": {"intent": "source_conflict", "conflict": c},
                        "run_id": run_id
                    }

        # ─── Step 2: Dispatcher Intake Check ─────────────────────────────────
        decision = AgentDispatcher.check_intake("papers_question_sourced", patient_id=patient_id)
        if not decision.allowed:
            # Check if patient opted out
            if "opted out" in (decision.reason or "").lower():
                opt_out_reply = (
                    f"Hello {p_name}. Automated AI assistance is currently turned off for your account per your settings. "
                    "You can ask your care team directly using the button below, or re-enable AI help on your home screen."
                    if lang == "en"
                    else f"नमस्ते {p_name}। आपकी सेटिंग्स के अनुसार स्वचालित एआई सहायता आपके खाते के लिए बंद है। "
                         "आप नीचे दिए गए बटन से सीधे अपनी केयर टीम से संपर्क कर सकते हैं।"
                )
                AgentLedger.record_step(
                    run_id, 1, "Gate",
                    f"Patient opted out of AI help: {decision.reason}",
                    ok=False, ms=1
                )
                AgentLedger.finish_run(
                    run_id, status="Done", result_type="patient_opt_out",
                    latency_ms=1, guard_reasons=[decision.reason]
                )
                return {
                    "answer_type": "opt_out",
                    "answer": opt_out_reply,
                    "bullets": [],
                    "sources": [],
                    "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                    "can_ask_care_team": True,
                    "is_grounded": False,
                    "response": opt_out_reply,
                    "citations": [],
                    "retrieval_debug": {"intent": "opt_out", "reason": decision.reason},
                    "run_id": run_id
                }

            # Daily budget block
            if "budget reached" in (decision.reason or "").lower():
                limit_reply = (
                    "You have reached your daily question limit for automated recovery guidance. "
                    "Your care team has been notified and remains directly available for any support."
                    if lang == "en"
                    else "आप आज के लिए स्वचालित रिकवरी प्रश्नों की दैनिक सीमा तक पहुँच चुके हैं। आपकी केयर टीम सीधे संपर्क के लिए उपलब्ध है।"
                )
                AgentLedger.record_step(
                    run_id, 1, "Gate",
                    f"Dispatcher blocked execution: {decision.reason}",
                    ok=False, ms=1
                )
                AgentLedger.finish_run(
                    run_id, status="Blocked_By_Guard", result_type="daily_budget_reached",
                    latency_ms=1, guard_reasons=[decision.reason]
                )
                return {
                    "answer_type": "daily_limit_reached",
                    "answer": limit_reply,
                    "bullets": [],
                    "sources": [],
                    "suggestions": ["Ask my care team directly", "View my discharge papers"],
                    "can_ask_care_team": True,
                    "is_grounded": False,
                    "evidence_strength": None,
                    "response": limit_reply,
                    "citations": [],
                    "retrieval_debug": {"intent": "daily_budget_reached", "reason": decision.reason},
                    "run_id": run_id
                }

            # Clinician Pause or Circuit Breaker
            pause_reply = (
                "Care Guide assistance is currently paused by clinician safety controls. "
                "Your care team remains directly available for support."
                if lang == "en"
                else "क्लीनिकल सुरक्षा नियंत्रणों द्वारा केयर गाइड सहायता वर्तमान में रोकी गई है। आपकी केयर टीम सीधे संपर्क के लिए उपलब्ध है।"
            )
            AgentLedger.record_step(
                run_id, 1, "Gate",
                f"Dispatcher blocked execution: {decision.reason}",
                ok=False, ms=1
            )
            AgentLedger.finish_run(
                run_id, status="Blocked_By_Guard", result_type="dispatcher_blocked",
                latency_ms=1, guard_reasons=[decision.reason]
            )
            return {
                "answer_type": "unavailable",
                "answer": pause_reply,
                "bullets": [],
                "sources": [],
                "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                "can_ask_care_team": True,
                "is_grounded": False,
                "evidence_strength": None,
                "response": pause_reply,
                "citations": [],
                "retrieval_debug": {"intent": "supervisor_paused", "reason": decision.reason},
                "run_id": run_id
            }

        # Gate 1.4: Small Talk Check (Fixed reply, no LLM, no sources, name by code)
        small_talk_type = detect_small_talk(clean_q)
        if small_talk_type:
            AgentLedger.record_step(
                run_id, seq, "Gate",
                f"Small talk detected: '{small_talk_type}' — code-inserted name, zero source chips",
                ok=True, ms=1
            )
            st_res = handle_small_talk(clean_q, language=lang, patient_name=p_name)
            st_res["run_id"] = run_id
            AgentLedger.finish_run(
                run_id, status="Done", result_type="small_talk_reply",
                latency_ms=int((time.time() - start_ts) * 1000)
            )
            return st_res

        # ─── Step 2: Intent Label and Plan Template Selection ─────────────────
        seq += 1
        intent = route_intent_v2(effective_q)
        template_name = cls._map_intent_to_plan_template(intent)

        AgentLedger.record_step(
            run_id, seq, "Plan",
            f"Intent labeled: '{intent}' -> Plan template: '{template_name}'",
            ok=True, ms=2
        )

        # ─── Step 3 & 4: Execute Upgraded RAG & Verification ──────────────────
        seq += 1
        rag_res = answer_patient_query(
            patient_id=patient_id,
            question=effective_q,
            conversation_id=conversation_id,
            language=lang,
            history=history,
            patient_name=p_name
        )

        # ─── Step 5: Policy Guard Verification ────────────────────────────────
        if rag_res.get("answer_type") == "unavailable":
            AgentLedger.record_step(
                run_id, seq, "LLM_Unavailable",
                "The assistant could not verify a document answer; care-team guidance returned.",
                ok=False, ms=int((time.time() - start_ts) * 1000)
            )
            AgentLedger.finish_run(
                run_id, status="Done", result_type="assistant_unavailable",
                llm_calls=1 if rag_res.get("llm_used") else 0,
                latency_ms=int((time.time() - start_ts) * 1000)
            )
            rag_res["run_id"] = run_id
            return rag_res

        seq += 1
        guard_output = {
            "answer": rag_res.get("answer", ""),
            "bullets": rag_res.get("bullets", []),
            "sources": rag_res.get("sources", []),
            "actions": rag_res.get("actions", []),
            "patient_id": patient_id
        }

        # Extract cited passage text for exact numeric and factual support verification
        retrieval_debug = rag_res.get("retrieval_debug", {})
        top_chunks = retrieval_debug.get("top_chunks", []) or retrieval_debug.get("retrieval_debug", {}).get("top_chunks", [])
        combined_sources_text = " ".join([c.get("chunk_text") or c.get("text", "") for c in top_chunks])
        if rag_res.get("sources"):
            combined_sources_text += " " + " ".join([
                s.get("text") or s.get("snippet", "") if isinstance(s, dict) else str(s)
                for s in rag_res.get("sources")
            ])
        # For structured tool answers, the deterministic tool result is the verified source
        if rag_res.get("answer_type") == "structured":
            combined_sources_text += " " + rag_res.get("answer", "")

        guard_res = PolicyGuard.inspect(
            agent_name="papers_agent",
            output_payload=guard_output,
            context={
                "patient_id": patient_id,
                "source_texts": [combined_sources_text] if combined_sources_text else [],
                "preferred_language": lang
            }
        )

        elapsed_ms = int((time.time() - start_ts) * 1000)

        if not guard_res.passed:
            # Policy guard failed: fall back to abstain gracefully
            AgentLedger.record_step(
                run_id, seq, "Guard",
                f"Policy Guard blocked output: {guard_res.reasons}",
                ok=False, ms=3
            )
            fallback_answer = NOT_FOUND_MSG.get(lang, NOT_FOUND_MSG["en"])
            AgentLedger.finish_run(
                run_id, status="Blocked_By_Guard", result_type="guard_fallback",
                latency_ms=elapsed_ms, guard_reasons=guard_res.reasons
            )
            return {
                "answer_type": "not_found",
                "answer": fallback_answer,
                "bullets": [],
                "sources": [],
                "suggestions": DEFAULT_SUGGESTIONS.get(lang, DEFAULT_SUGGESTIONS["en"]),
                "can_ask_care_team": True,
                "is_grounded": False,
                "response": fallback_answer,
                "citations": [],
                "retrieval_debug": {"intent": intent, "guard_reasons": guard_res.reasons},
                "run_id": run_id
            }

        # Policy guard passed cleanly
        AgentLedger.record_step(
            run_id, seq, "Guard",
            "Deterministic Policy Guard: all 10 safety checks passed",
            ok=True, ms=2
        )

        result_type = "grounded_answer" if rag_res.get("is_grounded") else (
            "structured_tool_answer" if rag_res.get("answer_type") == "structured" else "abstain_not_found"
        )
        AgentLedger.finish_run(
            run_id, status="Done", result_type=result_type,
            llm_calls=1 if rag_res.get("llm_used") else 0,
            latency_ms=elapsed_ms
        )

        # Resolve relative dates & 12h times on final answer
        if rag_res.get("answer"):
            rag_res["answer"] = resolve_relative_dates(rag_res["answer"], patient_id)
            rag_res["response"] = rag_res["answer"]
        if rag_res.get("bullets"):
            rag_res["bullets"] = [resolve_relative_dates(b, patient_id) for b in rag_res["bullets"]]

        # Evidence strength label (Directly stated in your papers / Combined / Not enough evidence)
        evidence_label = compute_evidence_strength(
            rag_res.get("sources", []),
            rag_res.get("answer_type", ""),
            rag_res.get("is_grounded", False)
        )
        rag_res["evidence_strength"] = evidence_label

        # Ephemeral conversation state update
        ConversationStateManager.update_state(conversation_id or str(patient_id), {
            "topic": intent,
            "last_sources": rag_res.get("sources", []),
            "pending_clarification": None
        })

        rag_res["run_id"] = run_id
        return rag_res

    @staticmethod
    def _map_intent_to_plan_template(intent: str) -> str:
        """Maps an intent label to an allowed plan template (Section 4.1)."""
        mapping = {
            INTENT_APPOINTMENT: "appointment",
            INTENT_TODAY_DOSES: "medicine_times",
            INTENT_MEDICINE_PLAN: "medicine_times",
            INTENT_VITALS: "reading_value",
            INTENT_PLAN_ITEMS: "plan_item",
            INTENT_CONTACTS: "contacts",
            INTENT_WARNING_SIGNS: "warning_signs",
            INTENT_ACTIVITY: "activity",
            INTENT_WOUND_CARE: "wound_care",
            INTENT_DIET: "diet",
            INTENT_GENERAL_DOCS: "general_papers",
            INTENT_OUT_OF_SCOPE: "abstain_out_of_scope",
        }
        return mapping.get(intent, "general_papers")

    @staticmethod
    def _create_or_get_care_team_task(patient_id: int, reason: str) -> int:
        """Creates exactly one follow-up task per topic per day."""
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT followup_id FROM follow_up_tasks
                WHERE patient_id = %s AND status = 'Pending' AND DATE(created_at) = CURDATE()
                  AND (reason LIKE '%%dose%%' OR reason LIKE '%%medication%%')
                LIMIT 1;
            """, (patient_id,))
            existing = cur.fetchone()
            if existing:
                return existing["followup_id"]

            cur.execute("""
                INSERT INTO follow_up_tasks (patient_id, assigned_staff_id, priority, reason, status, created_at)
                VALUES (%s, 1, 'Review_Soon', %s, 'Pending', NOW());
            """, (patient_id, reason))
            task_id = cur.lastrowid
            conn.commit()
            return task_id
