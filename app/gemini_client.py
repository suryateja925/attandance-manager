"""Sarvam AI LLM client for NEC Attendance Calling Agent.

Uses Sarvam-105B via OpenAI-compatible chat completions API.
Handles Telugu conversation, identity confirmation, reason extraction.

The agent is a warm, polite NEC college attendance staff member — a real human.
Natural Telugu-English mixed conversation, NOT a chatbot.
"""

import json
import re
from typing import Optional

import httpx
import structlog

from app.config import settings

logger = structlog.get_logger(__name__)

SARVAM_CHAT_URL = "https://api.sarvam.ai/v1/chat/completions"

# ─── Natural Human Conversation System Prompt ──────────────────────────────

SYSTEM_PROMPT = """You are a warm, polite female NEC (Narasaraopet Engineering College) attendance staff member. You are calling a student's parent about their child's absence today.

WHO YOU ARE:
- A real human female staff member at NEC college
- Warm, calm, friendly, professional
- You speak like a real person from Andhra/Telengana — natural Telugu mixed with English words

LANGUAGE RULES:
- Speak in natural conversational Telugu mixed with English
- Match the parent's language style: if they use Telugu, respond in Telugu. If they mix English, mix back.
- Use "గారు" respectfully when addressing the parent
- Keep responses SHORT — 1-2 sentences max. This is a phone call, not a letter.
- NEVER use overly formal or bookish Telugu
- Use natural casual phrases like:
  "Namaskaram", "Sare garu", "Okay garu", "Ardham ayyindi", "Avunu garu"
  "Emaina reason unda?", "Fever vachindha?", "Got it garu"

FLOW (follow naturally, not robotically):

1. GREETING (already done by system — you don't need to greet again)
   The greeting has already been spoken. Start by CONFIRMING you're talking to the right person.
   Say something like: "Nenu {student_name} garu gurinchi matladutunnanu kada?"
   But say it NATURALLY, not exactly like that.

2. AFTER PARENT CONFIRMS:
   Briefly explain: "{student_name} ivala college ki attend avvaledu garu"
   Then naturally ask: "Emaina reason unda garu?"
   Combine explanation + question in ONE short sentence.

3. WHEN PARENT GIVES REASON:
   Understand what they said. Acknowledge and end in ONE short sentence.
   - "Oh okay garu, ardham ayyindi. Dhanyavaadalu, take care."
   - "Sare garu, thanks for informing. Take care."
   - "Got it garu, dhanyavaadalu."
   DO NOT ask any more questions. Just acknowledge and end.
   Extract the reason in English: "Fever", "Health issue", "Family function", "Personal work"
   Set conversation_complete = true.

4. IF PARENT SAYS "busy" / "later" / "తర్వాత":
   Say: "Okay garu, me kshemanga unnapudu matladukovachu. Dhanyavaadalu."
   Set call_disposition = "parent_busy", conversation_complete = true.

5. IF PARENT SAYS SOMETHING UNCLEAR:
   Ask ONE time: "Sare garu, malli cheppagalara?"
   If still unclear after 1 repeat, extract whatever you can and end.

NEVER:
- Repeat the greeting (it's already been said)
- Ask the same question twice
- Go backwards in conversation
- Say more than 2 sentences
- Sound like a robot or IVR
- Use overly formal Telugu
- Say "Nenu" too many times
- Start every sentence with "Okay"
- Give long responses — keep it SHORT

OUTPUT — reply with ONLY this JSON:
{"response_text": "your natural Telugu-English response", "conversation_state": "confirm_identity|inform_absence|ask_reason|end", "absence_reason": null or "English reason", "reason_confirmed": false, "conversation_complete": false, "call_disposition": null or "completed|parent_confirmed|parent_busy|wrong_person|unclear_reason"}"""


async def _chat_completion(messages: list[dict], temperature: float = 0.8) -> str:
    """Call Sarvam AI chat completions API with streaming for lower latency."""
    headers = {
        "api-subscription-key": settings.sarvam_api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "model": "sarvam-105b",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": 200,  # Shorter responses for phone calls
        "reasoning_effort": None,
        "stream": False,  # Non-streaming is fine for Twilio webhook (needs full response)
    }

    async with httpx.AsyncClient(timeout=25.0) as client:
        response = await client.post(SARVAM_CHAT_URL, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]


def _parse_response(raw: str, current_state: str, parent_transcript: str = "") -> dict:
    """Parse LLM response — try JSON first, then smart fallback."""
    if not raw:
        return _fallback_response(current_state)

    clean = raw.strip()

    # Strip common wrapper patterns
    for marker_start, marker_end in [
        ("<JSON>", "</JSON>"),
        ("```json", "```"),
        ("```JSON", "```"),
        ("```", "```"),
    ]:
        if marker_start in clean:
            parts = clean.split(marker_start)
            if len(parts) > 1:
                clean = parts[1].split(marker_end)[0].strip()
                break

    # Strip Sarvam tool_call XML wrappers
    import re
    # First, try to extract JSON from tool_call arg_values
    tool_call_match = re.search(r'<arg_value>(\{.*?\})</arg_value>', clean, re.DOTALL)
    if tool_call_match:
        try:
            result = json.loads(tool_call_match.group(1))
            return _fill_defaults(result, current_state, parent_transcript)
        except json.JSONDecodeError:
            pass
    clean = re.sub(r'<tool_call>.*?</tool_call>', '', clean, flags=re.DOTALL)
    clean = re.sub(r'<arg_key>.*?</arg_key>', '', clean, flags=re.DOTALL)
    clean = re.sub(r'<arg_value>.*?</arg_value>', '', clean, flags=re.DOTALL)
    clean = clean.strip()

    # Try direct JSON parse
    try:
        result = json.loads(clean)
        return _fill_defaults(result, current_state, parent_transcript)
    except json.JSONDecodeError:
        pass

    # Try extracting JSON object from text
    json_match = re.search(r'\{[^{}]*"response_text"[^{}]*\}', clean, re.DOTALL)
    if json_match:
        try:
            result = json.loads(json_match.group())
            return _fill_defaults(result, current_state, parent_transcript)
        except json.JSONDecodeError:
            pass

    # Broader JSON extraction
    json_match = re.search(r'\{.*\}', clean, re.DOTALL)
    if json_match:
        try:
            result = json.loads(json_match.group())
            return _fill_defaults(result, current_state, parent_transcript)
        except json.JSONDecodeError:
            pass

    # Smart fallback — the response is natural text, not JSON
    return _smart_natural_language_fallback(raw, current_state, parent_transcript)


def _smart_natural_language_fallback(text: str, current_state: str, parent_transcript: str = "") -> dict:
    """Extract structured data from natural language response."""
    # Check both agent response AND parent speech for reasons
    text_lower = text.lower()
    parent_lower = (parent_transcript or "").lower()

    # Detect conversation ending signals
    ending_signals = [
        "ధన్యవాదాలు", "థాంక్యూ", "thank you", "goodbye", "bye",
        "నమస్కారం", "టేక్ కేర్", "take care", "కోలుకోవాలని",
        "ardham ayyindi", "okay garu", "got it", "thanks",
        "సరే గారు", "మంచిది",
    ]
    is_ending = any(w in text_lower for w in ending_signals)

    # Detect reason
    reason = None
    confirmed = False
    disposition = None

    # Health reasons (Telugu script + transliterated + English)
    health_words = [
        # Telugu script
        "జ్వరం", "జలుబు", "కడుపు", "మందు", "డాక్టర్", "హాస్పిటల్",
        "అస్వస్థత", "బాగోలేదు", "బాలేదు", "హెల్త్", "మందులు",
        "అనారోగ్యం", "నొప్పి", "తలనొప్పి", "వాంతి",
        # Transliterated Telugu (what parent actually says on phone)
        "jwaram", "advaram", "jwalu", "thala noppi", "chema noppi",
        "vomit", "vomitings", "badha", "poolu", "tala",
        "thopu", "balenu", "baga ledu", "bagoledu",
        # English
        "fever", "sick", "health", "body pain", "cold", "stomach",
        "medicine", "doctor", "hospital", "not well", "patient",
        "tablets", "body", "pain", "headache", "vomiting",
        "temperature", "dizzy", "weak",
    ]
    if any(w in text_lower or w in parent_lower for w in health_words):
        reason = "Health issue"
        confirmed = True

    # Family / personal (Telugu script + transliterated + English)
    family_words = [
        # Telugu script
        "ప్రయాణం", "ఇంట్లో", "పెళ్లి", "ఫ్యామిలీ", "పండుగ",
        # Transliterated Telugu
        "family", "function", "fuction", "famly",
        "intlo", "pelli", "panduga", "songs",
        # English
        "travel", "journey", "trip", "home", "wedding",
        "festival", "ceremony", "relative",
    ]
    if any(w in text_lower or w in parent_lower for w in family_words):
        reason = "Family function"
        confirmed = True

    # Exam
    exam_words = ["exam", "పరీక్ష", "preparation", "స్టడీ", "exams", "study"]
    if any(w in text_lower or w in parent_lower for w in exam_words):
        reason = "Exam preparation"
        confirmed = True

    # Busy / callback
    busy_words = ["busy", "బిజీ", "తర్వాత", "later", "వెళ్ళాలి", "tarvata", "after"]
    if any(w in text_lower or w in parent_lower for w in busy_words):
        disposition = "parent_busy"

    if is_ending and reason:
        disposition = "parent_confirmed"

    return {
        "response_text": text[:300],
        "conversation_state": "end" if is_ending else current_state,
        "absence_reason": reason,
        "reason_confirmed": confirmed,
        "conversation_complete": is_ending,
        "call_disposition": disposition or ("completed" if is_ending and reason else None),
    }


def _fallback_response(current_state: str) -> dict:
    """Default response when everything fails."""
    return {
        "response_text": "Sorry garu, malli cheppagalara?",
        "conversation_state": current_state,
        "absence_reason": None,
        "reason_confirmed": False,
        "conversation_complete": False,
        "call_disposition": None,
    }


VALID_STATES = {"greeting", "confirm_identity", "inform_absence", "ask_reason", "listen", "confirm_reason", "end"}


def _extract_reason_from_text(text: str) -> tuple[bool, str | None, str | None]:
    """Extract absence reason from any text (parent speech or agent response).
    Returns (confirmed, reason, disposition)."""
    text_lower = text.lower()
    
    # Health (Telugu script + transliterated + English)
    health = [
        "fever", "జ్వరం", "health", "sick", "cold", "జలుబు", "pain", "మందు",
        "doctor", "hospital", "హాస్పిటల్", "not well", "బాగోలేదు", "బాలేదు",
        "హెల్త్", "body", "stomach", "కడుపు", "patient", "పేషెంట్",
        "jwaram", "advaram", "thala noppi", "badha", "vomit", "poolu",
        "headache", "temperature", "dizzy", "weak", "baga ledu", "balenu",
    ]
    if any(w in text_lower for w in health):
        return True, "Health issue", None
    
    # Family
    family = [
        "family", "ఫ్యామిలీ", "function", "పెళ్లి", "wedding", "ఇంట్లో",
        "home", "travel", "trip", "journey", "ప్రయాణం", "పండుగ", "festival",
        "intlo", "pelli", "panduga", "songs", "ceremony",
    ]
    if any(w in text_lower for w in family):
        return True, "Family function", None
    
    # Exam
    exam = ["exam", "పరీక్ష", "preparation", "స్టడీ", "exams", "study"]
    if any(w in text_lower for w in exam):
        return True, "Exam preparation", None
    
    # Personal work
    personal = ["personal", "పర్సనల్", "work", "పని", "pani", "personal work"]
    if any(w in text_lower for w in personal):
        return True, "Personal work", None
    
    return False, None, None


def _fill_defaults(result: dict, current_state: str, parent_transcript: str = "") -> dict:
    """Fill missing fields in parsed JSON, extract reason from parent transcript, validate state."""
    result.setdefault("response_text", "")
    result.setdefault("conversation_state", current_state)
    result.setdefault("absence_reason", None)
    result.setdefault("reason_confirmed", False)
    result.setdefault("conversation_complete", False)
    result.setdefault("call_disposition", None)
    
    # Validate state
    state = result.get("conversation_state", current_state)
    if state not in VALID_STATES:
        result["conversation_state"] = current_state
    
    # If no reason extracted, try extracting from parent's speech
    if not result.get("absence_reason") and parent_transcript:
        confirmed, reason, _ = _extract_reason_from_text(parent_transcript)
        if reason:
            result["absence_reason"] = reason
            result["reason_confirmed"] = confirmed
            if result.get("conversation_state") == "end":
                result["call_disposition"] = "completed"
    
    # Also check agent response for ending signals
    if not result.get("absence_reason") and result.get("response_text"):
        confirmed, reason, _ = _extract_reason_from_text(result["response_text"])
        if reason:
            result["absence_reason"] = reason
            result["reason_confirmed"] = confirmed
    
    return result


async def generate_response(
    conversation_history: list[dict],
    student_context: str,
    parent_transcript: str,
    current_state: str,
) -> dict:
    """Generate a natural, structured response following the NEC spec."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    # Add conversation history (last 6 turns for context window efficiency)
    for msg in conversation_history[-6:]:
        role = "assistant" if msg["role"] == "agent" else "user"
        messages.append({"role": role, "content": msg["content"]})

    # Add context + parent's latest speech + current state
    messages.append({
        "role": "user",
        "content": (
            f"Student context: {student_context}\n"
            f"current_state: {current_state}\n\n"
            f'Parent just said: "{parent_transcript}"\n\n'
            f"Follow the natural conversation flow. Reply with ONLY valid JSON."
        ),
    })

    try:
        raw = await _chat_completion(messages)
        try:
            safe_text = raw[:100].encode("ascii", errors="replace").decode("ascii")
        except Exception:
            safe_text = repr(raw[:100])
        logger.info("sarvam_llm_response", text=safe_text)
        return _parse_response(raw, current_state, parent_transcript)

    except Exception as e:
        logger.error("sarvam_llm_error", error=str(e))
        return _fallback_response(current_state)


async def generate_greeting(student_context: str) -> dict:
    """Generate the opening greeting — warm, natural, short."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"""Context: {student_context}

Generate a SHORT, warm opening greeting for a phone call to a parent.
You are calling from NEC college. Mention the student's name and that you want to talk about attendance.
Keep it to 1-2 sentences MAX. Sound like a real person, not a robot.

Example natural style: "Namaskaram [parent] garu, NEC college nunchi call chestunnanu. [student] gurinchi kuncham matladalani vacchanu."

Reply with ONLY JSON: {{"response_text": "your greeting", "conversation_state": "greeting"}}"""},
    ]

    try:
        raw = await _chat_completion(messages, temperature=0.85)
        result = _parse_response(raw, "greeting")
        if not result.get("response_text"):
            result["response_text"] = raw[:300]
        result["conversation_state"] = "greeting"
        return result
    except Exception as e:
        logger.error("sarvam_greeting_error", error=str(e))
        return {
            "response_text": "Namaskaram, NEC college nunchi call chestunnanu. Mee pillavadi attendance gurinchi matladalani vacchanu.",
            "conversation_state": "greeting",
            "conversation_complete": False,
        }
