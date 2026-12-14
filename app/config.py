"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings loaded from .env file."""

    # Gemini AI
    gemini_api_key: str = Field(default="", description="Google Gemini API key")
    gemini_model: str = Field(default="gemini-3.6-flash", description="Gemini model name")

    # Sarvam AI
    sarvam_api_key: str = Field(default="", description="Sarvam AI API key")

    # Sarvam Voice Agent (Outbound Calling)
    sarvam_voice_org_id: str = Field(default="", description="Sarvam Voice Agent org ID")
    sarvam_voice_workspace_id: str = Field(default="", description="Sarvam Voice Agent workspace ID")
    sarvam_voice_app_id: str = Field(default="", description="Sarvam Voice Agent app ID")
    sarvam_voice_connection_id: str = Field(default="", description="Sarvam Voice Agent connection ID")
    sarvam_voice_phone_number: str = Field(default="", description="Sarvam rented phone number")
    sarvam_voice_api_key: str = Field(default="", description="Sarvam Voice Agent API key (falls back to sarvam_api_key)")

    # Twilio (legacy - kept for compatibility)
    twilio_account_sid: str = Field(default="", description="Twilio Account SID")
    twilio_auth_token: str = Field(default="", description="Twilio Auth Token")
    twilio_phone_number: str = Field(default="", description="Twilio phone number (E.164)")

    # Exotel (India-native telephony)
    exotel_api_key: str = Field(default="", description="Exotel API Key")
    exotel_api_token: str = Field(default="", description="Exotel API Token")
    exotel_account_sid: str = Field(default="", description="Exotel Account SID")
    exotel_caller_id: str = Field(default="", description="Exotel ExoPhone number")
    exotel_phone_number: str = Field(default="", description="Exotel phone number display")

    # Application
    public_base_url: str = Field(default="http://localhost:8000", description="Public URL for webhooks")
    database_url: str = Field(default="sqlite:///./attendance.db", description="Database URL")

    # Call Settings
    enable_recording: bool = Field(default=False, description="Enable call recording")
    max_calls_per_batch: int = Field(default=10, description="Max calls per batch")
    call_delay_seconds: int = Field(default=10, description="Delay between calls in seconds")
    max_retries: int = Field(default=2, description="Max retry attempts per call")

    # TTS Settings (Sarvam Bulbul v3)
    tts_speaker: str = Field(default="ratan", description="TTS voice - ratan is best for Telugu")
    tts_pace: float = Field(default=0.95, description="TTS speech pace - slightly slower for natural feel")
    tts_sample_rate: int = Field(default=8000, description="TTS output sample rate in Hz")

    # Sarvam API models
    sarvam_stt_model: str = Field(default="saaras:v4", description="Sarvam STT model")
    sarvam_tts_model: str = Field(default="bulbul:v3", description="Sarvam TTS model")
    sarvam_language: str = Field(default="te-IN", description="Sarvam language code (Telugu)")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
    }


settings = Settings()
