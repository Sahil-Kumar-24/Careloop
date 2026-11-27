"""
app/llm.py — Single wrapper around the LLM API

CORE RULE:
"The LLM talks. Rules decide. Humans act."
- LLM output is text only. It must never create flags, change prescriptions, give diagnoses, or advise on doses.
- Every other module calls `generate()`. If you change provider, only this file changes.
- C13 Resilience: LLM failures are logged and the system keeps working.
"""

import os
import logging
from requests.exceptions import Timeout as RequestTimeout
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "../.env"))
load_dotenv(".env")
logger = logging.getLogger(__name__)

_client = None
LLM_HTTP_TIMEOUT_MS = 20_000


def _configured_api_key():
    for name in ("LLM_API_KEY", "GOOGLE_API_KEY"):
        api_key = os.getenv(name, "").strip()
        if api_key:
            return api_key
    return ""


def get_client():
    global _client
    if _client is None:
        api_key = _configured_api_key()
        if not api_key:
            raise RuntimeError("No Gemini API key is configured.")
        try:
            from google import genai
            from google.genai import types
        except ImportError:
            raise RuntimeError("The Google GenAI SDK is not installed.") from None
        _client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=LLM_HTTP_TIMEOUT_MS),
        )
    return _client


def generate(system: str, user: str) -> str:
    """Generate text with a finite Gemini HTTP transport timeout.

    Returns plain text, or a sentinel understood by the calling pipeline.
    """
    if not _configured_api_key():
        logger.info("LLM generation skipped because no API key is configured.")
        return "NOT_IN_DOCUMENTS"

    try:
        model_name = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
        response = get_client().models.generate_content(
            model=model_name,
            contents=f"{system}\n\n{user}",
        )
        return response.text or ""
    except RequestTimeout:
        logger.warning("LLM generation timed out after %d ms", LLM_HTTP_TIMEOUT_MS)
        return "TIMEOUT"
    except Exception as exc:
        logger.error("LLM generation failed (%s).", type(exc).__name__)
        return "NOT_IN_DOCUMENTS"
