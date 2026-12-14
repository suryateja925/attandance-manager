"""Sarvam Voice Agent client for outbound calls.

Uses Sarvam's Instant Outbound API to trigger AI voice calls.
The platform handles STT, LLM, TTS, and telephony natively.

API: POST https://apps.sarvam.ai/api/outbounds/v1/orgs/{org_id}/workspaces/{workspace_id}/outbounds
"""

import json
import httpx
import structlog

from app.config import settings

logger = structlog.get_logger(__name__)

SARVAM_VOICE_BASE = "https://apps.sarvam.ai/api/outbounds/v1"
SARVAM_ANALYTICS_BASE = "https://apps.sarvam.ai/api/analytics/v1"


def _get_voice_agent_config() -> dict:
    """Get the Voice Agent API config from settings."""
    org_id = getattr(settings, "sarvam_voice_org_id", "")
    workspace_id = getattr(settings, "sarvam_voice_workspace_id", "")
    api_key = getattr(settings, "sarvam_voice_api_key", "") or settings.sarvam_api_key

    if not org_id or not workspace_id:
        raise ValueError(
            "Sarvam Voice Agent not configured. "
            "Set SARVAM_VOICE_ORG_ID and SARVAM_VOICE_WORKSPACE_ID in .env"
        )
    if not api_key:
        raise ValueError(
            "Sarvam Voice Agent API key not configured. "
            "Set SARVAM_VOICE_API_KEY in .env"
        )

    return {
        "org_id": org_id,
        "workspace_id": workspace_id,
        "api_key": api_key,
        "app_id": getattr(settings, "sarvam_voice_app_id", ""),
        "connection_id": getattr(settings, "sarvam_voice_connection_id", ""),
        "agent_phone_number": getattr(settings, "sarvam_voice_phone_number", ""),
    }


def trigger_outbound_call(
    to_number: str,
    student_name: str = "",
    parent_name: str = "",
    student_id: str = "",
    branch: str = "",
    year: str = "",
    section: str = "",
    attendance_date: str = "",
    attendance_status: str = "absent",
    call_id: str = "",
    initial_bot_message: str = "",
    webhook_url: str = "",
    metadata: dict = None,
) -> dict:
    """
    Trigger an outbound call via Sarvam Voice Agent.

    Args:
        to_number: Parent's phone number (E.164 format, e.g. +919381202530)
        student_name: Student's name for personalization
        parent_name: Parent's name for personalization
        student_id: Student ID
        branch: Department/branch
        year: Year
        section: Section
        attendance_date: Date of absence
        attendance_status: Attendance status
        call_id: Internal call ID for tracking
        initial_bot_message: Custom opening message (uses agent default if empty)
        webhook_url: URL for call completion webhook
        metadata: Additional metadata to pass in webhook

    Returns:
        dict with attempt_id on success, or error
    """
    config = _get_voice_agent_config()

    if not config["app_id"]:
        return {"error": "SARVAM_VOICE_APP_ID not configured"}
    if not config["connection_id"]:
        return {"error": "SARVAM_VOICE_CONNECTION_ID not configured"}
    if not config["agent_phone_number"]:
        return {"error": "SARVAM_VOICE_PHONE_NUMBER not configured"}

    # Build agent variables — MUST match the variables defined in the
    # Sarvam Voice Agent app (indus.sarvam.ai → your agent config).
    # Only send variables that are actually registered in the agent.
    agent_variables = {
        # Input variables (agent reads these at conversation start)
        "student_name": student_name or "student",
        "college_name": "Narasaraopet Engineering College",
        "attendance_status": attendance_status or "absent",
        "gender": "",
        "call_disposition": "",
        "call_summary": "",
        "escalation_requested": "",
        "absence_reason": "",
    }

    # Build the request payload
    payload = {
        "app_config": {
            "app_id": config["app_id"],
            "app_version": 1,
            "app_type": "agent",
            "connection_config": {
                "connection_id": config["connection_id"],
                "agent_phone_number": config["agent_phone_number"],
            },
            "agent_variables": agent_variables,
        },
        "user_config": {
            "user_phone_number": to_number,
        },
    }

    # Add custom initial message if provided
    if initial_bot_message:
        payload["app_config"]["app_overrides"] = {
            "initial_bot_message": initial_bot_message,
        }

    # Add webhook config if provided
    if webhook_url:
        payload["webhook_config"] = {
            "url": webhook_url,
            "metadata": metadata or {},
        }

    url = (
        f"{SARVAM_VOICE_BASE}"
        f"/orgs/{config['org_id']}"
        f"/workspaces/{config['workspace_id']}"
        f"/outbounds"
    )

    headers = {
        "Content-Type": "application/json",
        "X-API-Key": config["api_key"],
    }

    try:
        resp = httpx.post(url, json=payload, headers=headers, timeout=30)

        if resp.status_code in (200, 201):
            data = resp.json()
            attempt_id = data.get("attempt_id", "")

            logger.info(
                "sarvam_voice_call_initiated",
                attempt_id=attempt_id,
                to=to_number,
                student_id=student_id,
                student_name=student_name,
            )

            return {
                "attempt_id": attempt_id,
                "status": "initiated",
                "to": to_number,
            }
        else:
            error_detail = resp.text
            logger.error(
                "sarvam_voice_call_failed",
                status=resp.status_code,
                error=error_detail[:500],
                to=to_number,
                student_id=student_id,
            )

            # Parse error message
            try:
                error_json = resp.json()
                error_msg = error_json.get("detail", error_json.get("message", error_detail[:300]))
            except Exception:
                error_msg = error_detail[:300]

            return {
                "error": error_msg,
                "status": "failed",
                "http_status": resp.status_code,
            }

    except httpx.TimeoutException:
        logger.error("sarvam_voice_call_timeout", to=to_number)
        return {"error": "Sarvam Voice API timeout", "status": "failed"}
    except Exception as e:
        logger.error("sarvam_voice_call_error", error=str(e), to=to_number)
        return {"error": str(e), "status": "failed"}


def fetch_call_status(attempt_id: str) -> dict:
    """
    Fetch call status from Sarvam Voice Agent Analytics API.
    
    Flow:
    1. Query /analytics/.../attempts with filter on attempt_id → get status + interaction_id
    2. If call completed, fetch /analytics/.../transcripts/{interaction_id} → get transcript
    3. Extract reason/action from agent_variables in the attempt data
    """
    config = _get_voice_agent_config()
    
    headers = {
        "Content-Type": "application/json",
        "X-API-Key": config["api_key"],
    }
    
    # Step 1: Query attempts endpoint to find this attempt and get its status
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    # Wider window to handle delays in analytics availability
    window_start = now - timedelta(hours=6)
    
    attempts_url = (
        f"{SARVAM_ANALYTICS_BASE}"
        f"/{config['org_id']}"
        f"/{config['workspace_id']}"
        f"/{config['app_id']}"
        f"/attempts"
    )
    
    # Sarvam analytics GET endpoint — pass filter_conditions as JSON string in query params
    filter_conditions = [
        {
            "id": "1",
            "field": "attempt_id",
            "operator": "equals",
            "value": attempt_id,
        }
    ]
    
    params = {
        "start_datetime": window_start.isoformat(),
        "end_datetime": now.isoformat(),
        "limit": 20,
        "filter_conditions": json.dumps(filter_conditions),
    }
    
    try:
        resp = httpx.get(attempts_url, headers=headers, params=params, timeout=15)
        
        if resp.status_code != 200:
            logger.error("sarvam_attempts_fetch_failed", status=resp.status_code, attempt_id=attempt_id, body=resp.text[:300])
            return {"error": f"Sarvam attempts API returned {resp.status_code}", "status": "unknown"}
        
        data = resp.json()
        items = data.get("items", [])
        
        # If filter didn't work (API returned all items), search client-side
        matched = [i for i in items if i.get("attempt_id") == attempt_id]
        if matched:
            items = matched
        
        if not items:
            # Not yet available — call may still be in progress or analytics lag
            logger.info("sarvam_attempt_not_found_yet", attempt_id=attempt_id)
            return {"attempt_id": attempt_id, "call_status": "in_progress", "messages": [], "transcript": ""}
        
        attempt = items[0]
        
        # Map Sarvam connectivity_status to our status
        connectivity = (attempt.get("connectivity_status") or "").lower()
        duration = attempt.get("duration_in_seconds", 0) or 0
        agent_variables = attempt.get("agent_variables") or {}
        interaction_id = attempt.get("interaction_id") or ""
        failure_reason = attempt.get("failure_reason") or ""
        
        # Map connectivity_status to our internal status
        status_map = {
            "completed": "completed",
            "connected": "completed",
            "failed": "failed",
            "busy": "busy",
            "no_answer": "no_answer",
            "no-answer": "no_answer",
            "not_reachable": "no_answer",
            "rejected": "rejected",
            "cancelled": "cancelled",
            "canceled": "cancelled",
            "initiated": "initiated",
            "ringing": "ringing",
            "in_progress": "in_progress",
            "in-progress": "in_progress",
        }
        our_status = status_map.get(connectivity, connectivity or "in_progress")
        
        # Extract reason and action from agent_variables
        absence_reason = (
            agent_variables.get("absence_reason", "")
            or agent_variables.get("reason", "")
            or ""
        )
        action = (
            agent_variables.get("action", "")
            or agent_variables.get("call_disposition", "")
            or ""
        )
        
        logger.info(
            "sarvam_attempt_fetched",
            attempt_id=attempt_id,
            interaction_id=interaction_id,
            status=our_status,
            duration=duration,
            absence_reason=absence_reason[:100] if absence_reason else "",
        )
        
        # Step 2: If call completed and we have interaction_id, fetch transcript
        transcript = ""
        messages = []
        
        if our_status == "completed" and interaction_id:
            transcript_result = _fetch_transcript(config, headers, interaction_id)
            transcript = transcript_result.get("transcript", "")
            messages = transcript_result.get("messages", [])
            # Also try to get reason from transcript if not in agent_variables
            if not absence_reason and transcript_result.get("absence_reason"):
                absence_reason = transcript_result["absence_reason"]
        
        # Step 3: Extract reason from call_summary if empty or meaningless
        _EMPTY_REASONS = {"", "not_provided", "no reason given", "unknown", "none"}
        reason_is_empty = (absence_reason or "").lower().strip() in _EMPTY_REASONS
        if reason_is_empty:
            call_summary = agent_variables.get("call_summary", "")
            if call_summary:
                extracted = _extract_reason_from_summary(call_summary)
                if extracted:
                    absence_reason = extracted
        
        # Step 4: Extract reason from conversation messages as final fallback
        if reason_is_empty and messages:
            extracted = _extract_reason_from_messages(messages)
            if extracted:
                absence_reason = extracted
        
        # Improve action: convert raw dispositions to human-readable actions
        disposition_map = {
            "reason_collected": "Reason collected — follow up if needed",
            "parent_busy_callback": "Parent busy — call back later",
            "call_disconnected": "Call disconnected — retry",
            "no_answer_or_unclear": "No clear answer — follow up",
        }
        if action in disposition_map:
            action = disposition_map[action]
        elif not action:
            if absence_reason:
                action = "Reason collected"
            elif our_status == "completed":
                action = "Call completed — no action needed"
            elif our_status == "busy":
                action = "Parent busy — retry later"
            elif our_status == "no_answer":
                action = "No answer — retry later"

        return {
            "attempt_id": attempt_id,
            "interaction_id": interaction_id,
            "call_status": our_status,
            "connectivity_status": connectivity,
            "failure_reason": failure_reason,
            "transcript": transcript,
            "messages": messages,
            "duration": duration,
            "absence_reason": absence_reason,
            "action": action,
            "agent_variables": agent_variables,
        }
        
    except httpx.TimeoutException:
        logger.error("sarvam_status_fetch_timeout", attempt_id=attempt_id)
        return {"error": "Sarvam API timeout", "status": "unknown"}
    except Exception as e:
        logger.error("sarvam_status_fetch_error", error=str(e), attempt_id=attempt_id)
        return {"error": str(e), "status": "unknown"}


def _extract_reason_from_summary(summary: str) -> str:
    """
    Extract absence reason from Sarvam's call_summary field.
    The summary typically says: 'The agent called ... the parent stated it was due to ...'
    """
    if not summary:
        return ""
    
    # Look for common patterns in the summary
    patterns = [
        r"due to\s+(.+?)(?:\.|;|$)",
        r"because of\s+(.+?)(?:\.|;|$)",
        r"reason\s+(?:was|is)\s+(.+?)(?:\.|;|$)",
        r"stated\s+(?:it was|that)\s+(.+?)(?:\.|;|$)",
        r"mentioned\s+(.+?)(?:\.|;|$)",
    ]
    
    import re
    summary_lower = summary.lower()
    
    for pattern in patterns:
        match = re.search(pattern, summary_lower)
        if match:
            reason = match.group(1).strip()
            # Clean up common artifacts
            reason = reason.strip(" ,;.")
            if reason and len(reason) > 2 and len(reason) < 100:
                return reason
    
    # Check for keywords indicating specific reasons
    reason_keywords = {
        "health issue": "Health issue",
        "health problem": "Health issue",
        "fever": "Fever",
        "sick": "Health issue",
        "not feeling well": "Health issue",
        "not well": "Health issue",
        "family function": "Family function",
        "wedding": "Family function",
        "festival": "Family function",
        "personal": "Personal reason",
        "travel": "Travel",
        "emergency": "Emergency",
        "doctor": "Medical appointment",
        "hospital": "Medical appointment",
        "tuition": "Tuition",
        "work": "Personal work",
        "no reason": "No reason given",
        "did not provide": "No reason given",
        "didn't provide": "No reason given",
        "not provided": "No reason given",
        "unclear": "Reason unclear",
    }
    
    for keyword, reason in reason_keywords.items():
        if keyword in summary_lower:
            return reason
    
    # Check for dispute patterns (parent claims student attended)
    dispute_keywords = [
        "claimed they sent",
        "confusion",
        "sent the student",
        "disputed",
        "discrepancy",
        "sent to college",
        "claims the student",
    ]
    for dk in dispute_keywords:
        if dk in summary_lower:
            return "Dispute — parent says student attended"
    
    return ""


def _extract_reason_from_messages(messages: list) -> str:
    """
    Extract absence reason from conversation messages (parent's responses).
    Looks at user messages for keywords indicating the reason.
    """
    if not messages:
        return ""
    
    # Collect all user (parent) messages
    parent_texts = []
    for msg in messages:
        role = (msg.get("role") or "").lower()
        if role in ("user", "parent", "caller"):
            content = msg.get("content", "")
            if content:
                parent_texts.append(content.lower())
    
    if not parent_texts:
        return ""
    
    combined = " ".join(parent_texts)
    
    # Keywords mapping (both English and Telugu patterns)
    reason_keywords = {
        # English
        "fever": "Fever",
        "health issue": "Health issue",
        "health problem": "Health issue",
        "not feeling well": "Health issue",
        "not well": "Health issue",
        "sick": "Health issue",
        "cold": "Cold",
        "cough": "Cough",
        "headache": "Headache",
        "stomach": "Stomach ache",
        "family function": "Family function",
        "wedding": "Family function",
        "marriage": "Family function",
        "festival": "Festival",
        "function": "Family function",
        "personal": "Personal reason",
        "emergency": "Emergency",
        "travel": "Travel",
        "journey": "Travel",
        "hospital": "Medical appointment",
        "doctor": "Medical appointment",
        "tuition": "Tuition",
        "work": "Personal work",
        # Telugu (transliterated)
        "jwaram": "Fever",
        "janjaram": "Fever",
        "kollopam": "Health issue",
        "arogyam": "Health issue",
        "andariki": "Family function",
        "pelli": "Family function",
        "sutralu": "Family function",
        "oota": "Travel",
        "bayata": "Personal reason",
    }
    
    for keyword, reason in reason_keywords.items():
        if keyword in combined:
            return reason
    
    # Check for dispute patterns in parent messages
    dispute_phrases = [
        "sent",  # "I sent him"
        "పంప",  # Telugu: sent
        "వచ్చా",  # Telugu: came
        "రాలేద",  # Telugu: didn't come (parent questioning)
        "ఏం చేస్తాను",  # Telugu: what can I do
    ]
    for dp in dispute_phrases:
        if dp in combined:
            # Check if parent is disputing the absence
            if any(w in combined for w in ["sent", "పంప", "వచ్చా", "ఏం చేస్తాను"]):
                return "Dispute — parent says student attended"
    
    return ""


def _fetch_transcript(config: dict, headers: dict, interaction_id: str) -> dict:
    """
    Fetch transcript for a completed interaction.
    
    API: GET https://apps.sarvam.ai/api/analytics/v1/{org_id}/{workspace_id}/{app_id}/transcripts/{interaction_id}
    """
    url = (
        f"{SARVAM_ANALYTICS_BASE}"
        f"/{config['org_id']}"
        f"/{config['workspace_id']}"
        f"/{config['app_id']}"
        f"/transcripts/{interaction_id}"
    )
    
    try:
        resp = httpx.get(url, headers=headers, timeout=15)
        
        if resp.status_code != 200:
            logger.error("sarvam_transcript_failed", status=resp.status_code, interaction_id=interaction_id, body=resp.text[:300])
            return {"transcript": "", "messages": []}
        
        data = resp.json()
        
        # Extract transcript text
        transcript_text = data.get("transcript", "")
        if not transcript_text and isinstance(data.get("messages"), list):
            # Build transcript from messages if top-level transcript is empty
            parts = []
            for msg in data["messages"]:
                role = msg.get("role", msg.get("speaker", ""))
                content = msg.get("content", msg.get("text", ""))
                if role and content:
                    parts.append(f"{role}: {content}")
            transcript_text = "\n".join(parts)
        
        # Extract messages
        messages = []
        raw_messages = data.get("messages", [])
        for msg in raw_messages:
            role = msg.get("role", msg.get("speaker", ""))
            content = msg.get("content", msg.get("text", ""))
            if role and content:
                messages.append({"role": role, "content": content})
        
        # Try to extract reason from transcript text
        absence_reason = ""
        # Simple heuristic: look for common reason patterns
        reason_keywords = ["fever", "health", "sick", "function", "emergency", "travel", "personal"]
        transcript_lower = transcript_text.lower()
        for kw in reason_keywords:
            if kw in transcript_lower:
                # Extract the sentence containing the keyword
                for sentence in transcript_text.replace(".\n", ". ").split(". "):
                    if kw in sentence.lower():
                        absence_reason = sentence.strip()
                        break
                break
        
        logger.info("sarvam_transcript_fetched", interaction_id=interaction_id, has_transcript=bool(transcript_text), msg_count=len(messages))
        
        return {
            "transcript": transcript_text,
            "messages": messages,
            "absence_reason": absence_reason,
            "raw": data,
        }
        
    except Exception as e:
        logger.error("sarvam_transcript_error", error=str(e), interaction_id=interaction_id)
        return {"transcript": "", "messages": []}


def parse_webhook_event(payload: dict) -> dict:
    """
    Parse a Sarvam Voice Agent webhook event.

    The webhook payload contains call outcome data including:
    - attempt_id
    - call_status
    - transcript
    - duration
    - metadata (our custom identifiers)
    """
    attempt_id = payload.get("attempt_id", "")
    call_status = payload.get("call_status", payload.get("status", ""))
    transcript = payload.get("transcript", "")
    duration = payload.get("duration", 0)
    metadata = payload.get("metadata", {})

    # Map Sarvam statuses to our statuses
    status_map = {
        "completed": "completed",
        "failed": "failed",
        "busy": "busy",
        "no_answer": "no_answer",
        "no-answer": "no_answer",
        "rejected": "rejected",
        "cancelled": "cancelled",
        "canceled": "cancelled",
        "initiated": "initiated",
        "ringing": "ringing",
        "in_progress": "answered",
        "in-progress": "answered",
    }

    our_status = status_map.get(call_status, call_status)

    # Extract conversation data
    conversation = payload.get("conversation", [])
    messages = []
    for turn in conversation:
        role = turn.get("role", turn.get("speaker", ""))
        content = turn.get("content", turn.get("text", ""))
        if role and content:
            messages.append({"role": role, "content": content})

    # Extract absence reason from agent_variables or transcript
    agent_variables = payload.get("agent_variables", {})
    absence_reason = (
        payload.get("absence_reason")
        or agent_variables.get("absence_reason")
        or ""
    )

    return {
        "attempt_id": attempt_id,
        "call_status": our_status,
        "original_status": call_status,
        "transcript": transcript,
        "messages": messages,
        "duration": duration,
        "absence_reason": absence_reason,
        "metadata": metadata,
        "raw_payload": payload,
    }
