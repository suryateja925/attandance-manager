# Sarvam AI Setup Guide

## 1. Create a Sarvam AI Account

1. Go to [https://dashboard.sarvam.ai/](https://dashboard.sarvam.ai/)
2. Sign up for an account
3. You'll receive **₹100 worth of free credits** on signup

## 2. Get API Key

1. Log in to the Sarvam Dashboard
2. Go to **API Keys** section
3. Generate a new API key
4. Copy the key — you'll need it for `.env`

## 3. Free Credits Breakdown

With ₹100 free credits, you can approximately:

| API | Rate | Approximate Usage |
|-----|------|-------------------|
| Speech-to-Text (STT) | ₹30/hour | ~3.3 hours of audio |
| Text-to-Speech (TTS) | ₹3/1000 chars | ~33,333 characters |

This is enough for approximately **50-100 short conversations** (each ~30 seconds of speech + ~200 chars of TTS response).

## 4. Speech-to-Text (STT)

### API Endpoint
```
POST https://api.sarvam.ai/speech-to-text
```

### Key Parameters
- `file`: Audio file (WAV, MP3, AAC, OGG, etc.)
- `model`: `saaras:v4` (latest) or `saaras:v3` (default)
- `language_code`: `te-IN` (Telugu)
- `mode`: `transcribe` (default)

### Example (Python)
```python
from sarvamai import SarvamAI

client = SarvamAI(api_subscription_key="your_key")
result = client.speech_to_text.transcribe(
    file="audio.wav",
    model="saaras:v4",
    language_code="te-IN"
)
print(result.transcript)
```

### Rate Limits (Starter Plan)
- REST API: 60 requests/min
- WebSocket: 20 concurrent connections

## 5. Text-to-Speech (TTS)

### API Endpoint
```
POST https://api.sarvam.ai/text-to-speech
```

### Key Parameters
- `text`: Text to convert (max 2500 chars for v3)
- `language_code`: `te-IN` (Telugu)
- `speaker`: Voice selection (30+ options)
- `model`: `bulbul:v3`
- `pace`: Speech speed (0.5-2.0, default 1.0)
- `speech_sample_rate`: 8000/16000/22050/24000 Hz

### Recommended Telugu Voices
- **Male:** `shubh` (default, natural), `aditya`, `rahul`
- **Female:** `priya`, `neha`, `kavya`, `kavitha`

### Example (Python)
```python
from sarvamai import SarvamAI

client = SarvamAI(api_subscription_key="your_key")
response = client.text_to_speech.convert(
    text="నమస్కారం, మీ పిల్లవాడు ఈ రోజు క్లాసుకు రాలేదు.",
    language_code="te-IN",
    speaker="shubh",
    model="bulbul:v3",
    speech_sample_rate=8000  # Telephony-compatible
)

import base64
audio_bytes = base64.b64decode("".join(response.audios))
with open("output.wav", "wb") as f:
    f.write(audio_bytes)
```

### Rate Limits (Starter Plan)
- REST API: 60 req/min (30 req/min for bulbul:v3)
- WebSocket: 60 concurrent

## 6. Audio Format for Telephony

For telephony compatibility (Zadarma PBX):
- Use **8000 Hz** sample rate (standard telephony)
- **WAV format** with PCM encoding
- **Mono channel**
- 16-bit samples

The application handles audio conversion automatically.

## 7. Environment Variables

```env
SARVAM_API_KEY=your_api_key_here
```

## 8. Monitoring Usage

1. Log in to [https://dashboard.sarvam.ai/](https://dashboard.sarvam.ai/)
2. Check **Credits** page for remaining balance
3. Check **Rate Limits** page for current limits
4. Add more credits when free credits are exhausted

## 9. Important Notes

- Free credits never expire
- Credits are shared across all Sarvam APIs
- STT works best with 16kHz audio but supports other sample rates
- TTS supports code-mixed text (Telugu + English)
- For production, consider the Pro plan (₹10,000) for higher rate limits
- API errors return `429` when rate limited — the app handles this with retry logic
