"""
LLM module for conversational inbound restaurant calls.
Uses Groq for natural receptionist dialogue plus structured intent extraction.
"""

import json
import logging
import os
import re
import time
from datetime import date

import httpx

from .prompts import get_system_prompt

logger = logging.getLogger(__name__)

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = os.getenv("MODEL_NAME", "qwen/qwen2.5-1.5b-instruct")
RESTAURANT_NAME = os.getenv("RESTAURANT_NAME", "Spice Garden")


def _blank_extracted() -> dict:
    """Blank extraction payload for safe downstream handling."""
    return {
        "date": None,
        "date_text": None,
        "time": None,
        "time_text": None,
        "party_size": None,
        "customer_name": None,
        "existing_date": None,
        "existing_date_text": None,
        "existing_time": None,
        "existing_time_text": None,
        "special_request": None,
    }


def _strip_code_fences(content: str) -> str:
    """Remove markdown fences if the model wraps JSON."""
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


class LLMProcessor:
    """Handles conversational LLM interactions for inbound restaurant calls."""

    def __init__(self):
        self.api_key = os.getenv("GROQ_API_KEY", "")
        self.conversation_history: dict[str, list] = {}
        self.prompt_language: dict[str, str] = {}
        self.client = httpx.AsyncClient(timeout=20.0)

    async def process_transcript(
        self,
        call_sid: str,
        transcript: str,
        language: str,
        booking_context: str = "",
        session_context: str = "",
    ) -> dict:
        """
        Process a caller transcript and return structured conversational output.
        """
        start_time = time.time()

        if call_sid not in self.conversation_history:
            today = date.today().isoformat()
            self.conversation_history[call_sid] = [
                {
                    "role": "system",
                    "content": get_system_prompt(language, today),
                }
            ]
            self.prompt_language[call_sid] = language
        elif self.prompt_language.get(call_sid) != language:
            self.conversation_history[call_sid].append(
                {
                    "role": "system",
                    "content": (
                        "The caller is now speaking in Tamil. Reply fully in Tamil."
                        if language == "ta"
                        else "The caller is now speaking in English. Reply fully in English."
                    ),
                }
            )
            self.prompt_language[call_sid] = language

        user_message = transcript.strip()
        if session_context:
            user_message += f"\n\n[SESSION CONTEXT]\n{session_context}"
        if booking_context:
            user_message += f"\n\n[BOOKING CONTEXT]\n{booking_context}"

        self.conversation_history[call_sid].append(
            {"role": "user", "content": user_message}
        )

        try:
            result = await self._call_groq(call_sid, language, transcript)
            result = self._normalize_result(result, language)
            result["latency_ms"] = round((time.time() - start_time) * 1000, 1)
            self.conversation_history[call_sid].append(
                {
                    "role": "assistant",
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
            return result
        except Exception as exc:
            logger.error("LLM processing error: %s", exc)
            fallback = self._normalize_result(
                self._demo_response(transcript, language),
                language,
            )
            fallback["latency_ms"] = round((time.time() - start_time) * 1000, 1)
            fallback["error"] = str(exc)
            return fallback

    async def _call_groq(self, call_sid: str, language: str, transcript: str) -> dict:
        """Call the Groq API when configured, otherwise use demo fallback."""
        if not self.api_key:
            return self._demo_response(transcript, language)

        response = await self.client.post(
            GROQ_API_URL,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": GROQ_MODEL,
                "messages": self.conversation_history[call_sid],
                "temperature": 0.2,
                "max_tokens": 500,
                "response_format": {"type": "json_object"},
            },
        )
        response.raise_for_status()

        content = response.json()["choices"][0]["message"]["content"]
        content = _strip_code_fences(content)
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return {
                "message": content,
                "language": language,
                "intent": "unknown",
                "extracted": _blank_extracted(),
                "missing_fields": [],
                "ready_to_book": False,
                "ready_to_cancel": False,
                "ready_to_reschedule": False,
                "should_end_call": False,
            }

    def _normalize_result(self, result: dict, fallback_language: str) -> dict:
        """Ensure the LLM output is safe and predictable."""
        extracted = _blank_extracted()
        extracted.update(result.get("extracted") or {})

        language = result.get("language")
        if language not in {"en", "ta"}:
            language = fallback_language

        missing_fields = result.get("missing_fields") or []
        if not isinstance(missing_fields, list):
            missing_fields = []

        message = (result.get("message") or "").strip()
        if not message:
            message = (
                "மன்னிக்கவும், அதை மீண்டும் சொல்ல முடியுமா?"
                if language == "ta"
                else "I am sorry, could you please say that once more?"
            )

        return {
            "message": message,
            "language": language,
            "intent": result.get("intent", "unknown"),
            "extracted": extracted,
            "missing_fields": missing_fields,
            "ready_to_book": bool(result.get("ready_to_book")),
            "ready_to_cancel": bool(result.get("ready_to_cancel")),
            "ready_to_reschedule": bool(result.get("ready_to_reschedule")),
            "should_end_call": bool(result.get("should_end_call")),
        }

    def _demo_response(self, transcript: str, language: str) -> dict:
        """Rule-based fallback for local demos or temporary API failures."""
        lower = transcript.lower()
        is_tamil = language == "ta"
        blank = _blank_extracted()

        if any(word in lower for word in ("bye", "goodbye", "thank you", "thanks")):
            return {
                "message": (
                    f"{RESTAURANT_NAME} அழைத்ததற்கு நன்றி. நல்ல நாளாக இருக்கட்டும்."
                    if is_tamil
                    else f"Thank you for calling {RESTAURANT_NAME}. Have a lovely day."
                ),
                "language": language,
                "intent": "goodbye",
                "extracted": blank,
                "missing_fields": [],
                "ready_to_book": False,
                "ready_to_cancel": False,
                "ready_to_reschedule": False,
                "should_end_call": True,
            }

        if any(word in lower for word in ("where", "location", "address")):
            return {
                "message": (
                    "நாங்கள் ஓமலூர் மெயின் ரோடு, சேலம் பகுதியில் இருக்கிறோம்."
                    if is_tamil
                    else "We are on Omalur Main Road in Salem."
                ),
                "language": language,
                "intent": "location",
                "extracted": blank,
                "missing_fields": [],
                "ready_to_book": False,
                "ready_to_cancel": False,
                "ready_to_reschedule": False,
                "should_end_call": False,
            }

        if any(word in lower for word in ("hour", "open", "close")):
            return {
                "message": (
                    "நாங்கள் தினமும் காலை 11 மணி முதல் இரவு 11 மணி வரை திறந்திருப்போம்."
                    if is_tamil
                    else "We are open every day from 11 AM to 11 PM."
                ),
                "language": language,
                "intent": "hours",
                "extracted": blank,
                "missing_fields": [],
                "ready_to_book": False,
                "ready_to_cancel": False,
                "ready_to_reschedule": False,
                "should_end_call": False,
            }

        if any(
            token in lower
            for token in (
                "book",
                "booking",
                "reserve",
                "table",
                "slot",
                "முன்பதிவு",
                "மேஜை",
            )
        ):
            return {
                "message": (
                    "நிச்சயம். எந்த தேதி, நேரம், எத்தனை பேருக்கு வேண்டும்?"
                    if is_tamil
                    else "Certainly. What date, time, and party size would you like?"
                ),
                "language": language,
                "intent": "booking",
                "extracted": blank,
                "missing_fields": ["date", "time", "party_size"],
                "ready_to_book": False,
                "ready_to_cancel": False,
                "ready_to_reschedule": False,
                "should_end_call": False,
            }

        return {
            "message": (
                "சரி. எப்படி உதவலாம்? முன்பதிவு, நேரம், இடம், மெனு எல்லாம் கேட்கலாம்."
                if is_tamil
                else "Of course. I can help with reservations, timings, location, menu, or special requests."
            ),
            "language": language,
            "intent": "question",
            "extracted": blank,
            "missing_fields": [],
            "ready_to_book": False,
            "ready_to_cancel": False,
            "ready_to_reschedule": False,
            "should_end_call": False,
        }

    def add_booking_result(self, call_sid: str, result_message: str, language: str):
        """Add booking result context to the conversation history."""
        if call_sid in self.conversation_history:
            self.conversation_history[call_sid].append(
                {
                    "role": "system",
                    "content": (
                        f"[BOOKING RESULT IN TAMIL]: {result_message}"
                        if language == "ta"
                        else f"[BOOKING RESULT IN ENGLISH]: {result_message}"
                    ),
                }
            )

    def clear_conversation(self, call_sid: str):
        """Clear conversation history for a completed call."""
        self.conversation_history.pop(call_sid, None)
        self.prompt_language.pop(call_sid, None)

    async def close(self):
        """Close the shared HTTP client."""
        await self.client.aclose()


llm_processor = LLMProcessor()
