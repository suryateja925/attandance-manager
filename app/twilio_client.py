"""Twilio REST API client for outbound calls.

Uses Twilio's call API to initiate outbound calls and TwiML webhooks
for real-time voice conversation with Gemini AI.
"""

from typing import Optional
from urllib.parse import quote

import structlog
from twilio.rest import Client as TwilioClient
from twilio.base.exceptions import TwilioRestException  # noqa: F401 — used in make_call error handling

from app.config import settings

logger = structlog.get_logger(__name__)

_twilio_client: Optional[TwilioClient] = None


def get_client() -> TwilioClient:
    """Get or create a Twilio REST client."""
    global _twilio_client
    if _twilio_client is None:
        if not settings.twilio_account_sid or not settings.twilio_auth_token:
            raise ValueError(
                "Twilio credentials not configured. "
                "Set TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN in .env"
            )
        _twilio_client = TwilioClient(
            settings.twilio_account_sid,
            settings.twilio_auth_token,
        )
    return _twilio_client


def make_call(
    to_number: str,
    from_number: Optional[str] = None,
    webhook_url: Optional[str] = None,
    status_callback_url: Optional[str] = None,
    custom_params: Optional[dict] = None,
) -> dict:
    """
    Initiate an outbound call via Twilio.

    Args:
        to_number: Parent/guardian phone number (E.164)
        from_number: Twilio phone number (defaults to settings)
        webhook_url: URL for TwiML instructions when call connects
        status_callback_url: URL for call status updates
        custom_params: Additional parameters to pass to webhook

    Returns:
        dict with call SID, status, etc.
    """
    client = get_client()
    caller_id = from_number or settings.twilio_phone_number

    if not caller_id:
        return {"error": "No Twilio phone number configured"}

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

    try:
        call_kwargs = dict(
            to=to_number,
            from_=caller_id,
            url=url,
            status_callback=status_cb,
            status_callback_method="POST",
        )

        # Trial accounts have limited parameter access — skip unsupported params
        try:
            call = client.calls.create(**call_kwargs)
        except Exception as e:
            err_msg = str(e).lower()
            if "trial" in err_msg or "disallowed" in err_msg or "400" in err_msg:
                # Retry with minimal params for trial accounts
                call_kwargs.pop("status_callback", None)
                call_kwargs.pop("status_callback_method", None)
                logger.warning("twilio_trial_retry", error=str(e)[:200])
                call = client.calls.create(**call_kwargs)
            else:
                raise

        logger.info(
            "twilio_call_initiated",
            call_sid=call.sid,
            to=to_number,
            from_number=caller_id,
            status=call.status,
        )

        return {
            "sid": call.sid,
            "status": call.status,
            "to": to_number,
            "from": caller_id,
        }

    except TwilioRestException as e:
        err_msg = str(e)
        # Provide helpful message for trial account issues
        user_msg = err_msg
        if "403" in err_msg or "verified" in err_msg.lower():
            user_msg = (
                f"Twilio Trial account: {to_number} must be verified as a "
                f"Caller ID. Go to console.twilio.com > Phone Numbers > "
                f"Verified Caller IDs and add {to_number}."
            )
        logger.error(
            "twilio_call_failed",
            error=err_msg,
            code=e.code,
            to=to_number,
        )
        return {
            "error": user_msg,
            "code": e.code,
            "status": "failed",
        }
    except Exception as e:
        logger.error("twilio_call_error", error=str(e), to=to_number)
        return {"error": str(e), "status": "failed"}


def get_call_status(call_sid: str) -> dict:
    """Get the current status of a call."""
    client = get_client()
    try:
        call = client.calls(call_sid).fetch()
        return {
            "sid": call.sid,
            "status": call.status,
            "duration": call.duration,
            "start_time": str(call.start_time) if call.start_time else None,
            "end_time": str(call.end_time) if call.end_time else None,
            "price": call.price,
            "price_unit": call.price_unit,
        }
    except TwilioRestException as e:
        return {"error": str(e)}
    except Exception as e:
        return {"error": str(e)}


def get_balance() -> dict:
    """Get Twilio account balance/info."""
    client = get_client()
    try:
        account = client.api.accounts(settings.twilio_account_sid).fetch()
        return {
            "friendly_name": account.friendly_name,
            "status": account.status,
            "type": account.type,
        }
    except Exception as e:
        return {"error": str(e)}


def _xml_attr(url: str) -> str:
    """Escape & for XML attributes."""
    return url.replace("&", "&amp;")


def generate_twiml_greeting(student_name: str, parent_name: str, call_id: str, branch: str = "") -> str:
    """Generate TwiML for the initial greeting using Sarvam TTS audio.
    After greeting, Record the parent's response for Sarvam STT processing.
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


def generate_twiml_play(audio_url: str, call_id: str, gather: bool = True) -> str:
    """Generate TwiML to play audio URL and optionally listen."""
    if gather:
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Gather input="speech" language="te-IN" speechTimeout="auto" action="/api/webhooks/twilio/gather?call_id={call_id}" method="POST">
    </Gather>
    <Redirect>/api/webhooks/twilio/gather?call_id={call_id}&amp;SpeechResult=</Redirect>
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


def verify_twilio_signature(request_url: str, params: dict, signature: str) -> bool:
    """Verify a Twilio webhook request signature."""
    from twilio.request_validator import RequestValidator

    if not settings.twilio_auth_token:
        return False

    validator = RequestValidator(settings.twilio_auth_token)
    return validator.validate(request_url, params, signature)
