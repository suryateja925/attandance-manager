"""Exotel REST API client for outbound calls.

Uses Exotel's Connect API to initiate outbound calls and TwiML webhooks
for real-time voice conversation with Gemini/Sarvam AI.

Exotel is India-native and supports +91 numbers without geographic restrictions.
"""

from typing import Optional
from urllib.parse import quote
import base64

import structlog
import requests

from app.config import settings

logger = structlog.get_logger(__name__)

EXOTEL_API_BASE = "https://api.exotel.com/v1"


def _get_auth() -> tuple[str, str]:
    """Get Exotel API credentials."""
    api_key = getattr(settings, "exotel_api_key", "")
    api_token = getattr(settings, "exotel_api_token", "")
    if not api_key or not api_token:
        raise ValueError(
            "Exotel credentials not configured. "
            "Set EXOTEL_API_KEY and EXOTEL_API_TOKEN in .env"
        )
    return api_key, api_token


def _get_account_sid() -> str:
    """Get Exotel Account SID."""
    sid = getattr(settings, "exotel_account_sid", "")
    if not sid:
        raise ValueError(
            "Exotel Account SID not configured. "
            "Set EXOTEL_ACCOUNT_SID in .env"
        )
    return sid


def _headers() -> dict:
    """Build Basic auth headers for Exotel API."""
    api_key, api_token = _get_auth()
    auth_str = base64.b64encode(f"{api_key}:{api_token}".encode()).decode()
    return {
        "Authorization": f"Basic {auth_str}",
        "Content-Type": "application/x-www-form-urlencoded",
    }


def _account_url(path: str = "") -> str:
    """Build Exotel API URL for this account."""
    sid = _get_account_sid()
    return f"{EXOTEL_API_BASE}/Accounts/{sid}{path}"


def make_call(
    to_number: str,
    from_number: Optional[str] = None,
    webhook_url: Optional[str] = None,
    status_callback_url: Optional[str] = None,
    custom_params: Optional[dict] = None,
) -> dict:
    """
    Initiate an outbound call via Exotel.

    Exotel's Connect API calls the From number first, then connects to To.
    For our AI agent, From = our ExoPhone (system), To = parent's phone.

    Args:
        to_number: Parent/guardian phone number (E.164 or local)
        from_number: ExoPhone number (defaults to settings)
        webhook_url: URL for TwiML instructions when call connects
        status_callback_url: URL for call status updates
        custom_params: Additional parameters to pass to webhook

    Returns:
        dict with call SID, status, etc.
    """
    caller_id = from_number or getattr(settings, "exotel_caller_id", "") or settings.twilio_phone_number

    if not caller_id:
        return {"error": "No ExoPhone number configured. Set EXOTEL_CALLER_ID in .env"}

    # Build the webhook URL with student context as query params
    base_url = webhook_url or f"{settings.public_base_url}/api/webhooks/twilio/voice"
    params = {}
    if custom_params:
        for k, v in custom_params.items():
            params[k] = str(v)

    if params:
        query = "&".join(f"{k}={quote(str(v))}" for k, v in params.items())
        url = f"{base_url}?{query}"
    else:
        url = base_url

    status_cb = status_callback_url or f"{settings.public_base_url}/api/webhooks/twilio/status"

    # Exotel Connect API: calls From first, then connects To
    # From = ExoPhone (system), To = parent's number
    payload = {
        "From": caller_id,
        "To": to_number,
        "CallerId": caller_id,
        "CallType": "trans",
        "StatusCallback": status_cb,
        "Record": "false",
    }

    # Add a stream URL for real-time audio if we want WebSocket-based AI
    # For now, use TwiML URL-based approach

    try:
        resp = requests.post(
            _account_url("/Calls/connect"),
            headers=_headers(),
            data=payload,
            timeout=15,
        )

        if resp.status_code in (200, 201):
            data = resp.json()
            call_data = data.get("Call", {})
            call_sid = call_data.get("Sid", "")
            status = call_data.get("Status", "unknown")

            logger.info(
                "exotel_call_initiated",
                call_sid=call_sid,
                to=to_number,
                from_number=caller_id,
                status=status,
            )

            return {
                "sid": call_sid,
                "status": status,
                "to": to_number,
                "from": caller_id,
            }
        else:
            error_msg = resp.text
            # Parse XML error response
            if "<RestException>" in error_msg:
                import re
                msg_match = re.search(r"<Message>(.*?)</Message>", error_msg)
                if msg_match:
                    error_msg = msg_match.group(1)

            logger.error(
                "exotel_call_failed",
                status=resp.status_code,
                error=error_msg[:300],
                to=to_number,
            )

            # Provide helpful error messages
            user_msg = error_msg
            if "Insufficient balance" in error_msg:
                user_msg = (
                    f"Exotel account has insufficient balance. "
                    f"Please recharge at my.exotel.com. Error: {error_msg[:200]}"
                )
            elif "does not exist" in error_msg.lower():
                user_msg = (
                    f"ExoPhone number '{caller_id}' not found. "
                    f"Check EXOTEL_CALLER_ID in .env."
                )

            return {
                "error": user_msg,
                "status": "failed",
            }

    except requests.exceptions.Timeout:
        logger.error("exotel_call_timeout", to=to_number)
        return {"error": "Exotel API timeout. Check network.", "status": "failed"}
    except Exception as e:
        logger.error("exotel_call_error", error=str(e), to=to_number)
        return {"error": str(e), "status": "failed"}


def get_call_status(call_sid: str) -> dict:
    """Get the current status of a call from Exotel."""
    try:
        resp = requests.get(
            _account_url(f"/Calls/{call_sid}.json"),
            headers=_headers(),
            timeout=10,
        )

        if resp.status_code == 200:
            data = resp.json()
            call_data = data.get("Call", {})
            return {
                "sid": call_data.get("Sid", call_sid),
                "status": call_data.get("Status", "unknown"),
                "duration": call_data.get("Duration"),
                "start_time": call_data.get("StartTime"),
                "end_time": call_data.get("EndTime"),
                "price": call_data.get("Price"),
            }
        else:
            return {"error": f"Exotel API error {resp.status_code}"}

    except Exception as e:
        return {"error": str(e)}


def get_balance() -> dict:
    """Get Exotel account info."""
    try:
        resp = requests.get(
            _account_url(".json"),
            headers=_headers(),
            timeout=10,
        )
        if resp.status_code == 200:
            data = resp.json()
            account = data.get("Account", {})
            return {
                "friendly_name": account.get("FriendlyName"),
                "status": account.get("Status"),
                "type": account.get("Type"),
            }
        return {"error": f"HTTP {resp.status_code}"}
    except Exception as e:
        return {"error": str(e)}


# ── TwiML Generation (Exotel supports TwiML like Twilio) ──────────────

def _xml_attr(url: str) -> str:
    """Escape & for XML attributes."""
    return url.replace("&", "&amp;")


def generate_twiml_greeting(student_name: str, parent_name: str, call_id: str, branch: str = "") -> str:
    """Generate TwiML for the initial greeting using Sarvam TTS audio.
    After greeting, Gather the parent's response for Sarvam STT processing.
    """
    import urllib.parse
    base = settings.public_base_url
    sn = urllib.parse.quote(student_name)
    pn = urllib.parse.quote(parent_name)
    bn = urllib.parse.quote(branch)
    audio_url = _xml_attr(f"{base}/api/audio/greeting?call_id={call_id}&student_name={sn}&parent_name={pn}&branch={bn}")
    action_url = _xml_attr(f"{base}/api/webhooks/twilio/gather?call_id={call_id}")

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Gather input="speech" language="te-IN" speechTimeout="auto" timeout="15" action="{action_url}" method="POST">
    </Gather>
    <Redirect>{action_url}&amp;SpeechResult=</Redirect>
</Response>"""


def generate_twiml_say(text: str, call_id: str, gather: bool = True) -> str:
    """Generate TwiML to speak text via Sarvam TTS audio and optionally record response."""
    import hashlib, urllib.parse
    text_hash = hashlib.md5(text.encode()).hexdigest()[:8]
    base = settings.public_base_url
    encoded = urllib.parse.quote(text)
    audio_url = _xml_attr(f"{base}/api/audio/tts?text={encoded}&call_id={call_id}&h={text_hash}")
    action_url = _xml_attr(f"{base}/api/webhooks/twilio/gather?call_id={call_id}")

    if gather:
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Gather input="speech" language="te-IN" speechTimeout="auto" timeout="15" action="{action_url}" method="POST">
    </Gather>
    <Redirect>{action_url}&amp;SpeechResult=</Redirect>
</Response>"""
    else:
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Pause length="1"/>
    <Hangup/>
</Response>"""


def generate_twiml_hangup() -> str:
    """Generate TwiML to end the call."""
    import urllib.parse
    base = settings.public_base_url
    text = "Okay garu, dhanyavaadalu. Take care. Namaskaram."
    encoded = urllib.parse.quote(text)
    audio_url = _xml_attr(f"{base}/api/audio/tts?text={encoded}&call_id=hangup")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Pause length="1"/>
    <Hangup/>
</Response>"""
