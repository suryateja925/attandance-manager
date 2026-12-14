# NEC AI Attendance Calling Agent

An automated AI-powered system that calls parents/guardians of absent students at Narasaraopet Engineering College (NEC), speaks in Telugu, informs them of the absence, asks for the reason, and records the results.

## Architecture

```
CSV Import → Student DB → Call Scheduler → Zadarma PBX → Parent Phone
                                                              ↓
Dashboard ← SQLite DB ← Conversation Result ← Gemini AI ← Sarvam STT
```

### Voice Pipeline (Real-Time SIP Approach)

1. System registers as SIP phone on Zadarma PBX extension
2. Zadarma callback bridges parent to our SIP phone
3. We auto-answer — both parties connected
4. Parent speaks → RTP audio stream → PyVoIP captures
5. Audio chunks → Sarvam STT → Telugu transcript
6. Transcript → Gemini AI → intelligent Telugu response
7. Response text → Sarvam TTS → audio bytes
8. Audio bytes → RTP stream → parent hears response
9. Loop until conversation ends

**No human intervention required.**

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn, AsyncIO
- **LLM:** Google Gemini (configurable model)
- **STT:** Sarvam AI (saaras:v4, Telugu support)
- **TTS:** Sarvam AI (bulbul:v3, 30+ voices)
- **Telephony:** Zadarma PBX + Callback API + PyVoIP (SIP phone)
- **Database:** SQLite (SQLAlchemy ORM, PostgreSQL-ready)
- **Frontend:** HTML/CSS/JavaScript

## Requirements

- Python 3.11+
- Zadarma account with API keys and PBX
- Sarvam AI account with API key
- Google Gemini API key
- ngrok (for webhook testing)

## Installation

```bash
# Clone the repository
git clone <repo-url>
cd NEC-AI-Attendance-Agent

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys
```

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GEMINI_API_KEY` | Yes | Google Gemini API key |
| `GEMINI_MODEL` | Yes | Gemini model name (e.g., `gemini-2.5-flash`) |
| `SARVAM_API_KEY` | Yes | Sarvam AI API key |
| `ZADARMA_KEY` | Yes | Zadarma API key |
| `ZADARMA_SECRET` | Yes | Zadarma API secret |
| `ZADARMA_SIP` | Yes | Zadarma SIP/extension number (e.g., `100`) |
| `ZADARMA_PHONE_NUMBER` | Yes | Zadarma virtual phone number |
| `PUBLIC_BASE_URL` | Yes | Public URL for webhooks (e.g., ngrok URL) |
| `DATABASE_URL` | No | Database URL (default: SQLite) |
| `ENABLE_RECORDING` | No | Enable call recording (default: `false`) |
| `MAX_CALLS_PER_BATCH` | No | Max calls per batch (default: `10`) |
| `CALL_DELAY_SECONDS` | No | Delay between calls (default: `10`) |
| `MAX_RETRIES` | No | Max retry attempts (default: `2`) |

## CSV Format

Create `data/absent.csv` with these columns:

```csv
student_id,student_name,parent_name,parent_phone,date,attendance_status,department,year,section
CS2024001,Ravi Kumar,Ramesh Kumar,+91XXXXXXXXXX,2024-01-15,absent,Computer Science,2nd Year,A
```

## Running

```bash
# Start the web server
python -m app.cli serve

# Or with uvicorn directly
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Import CSV and make calls
python -m app.cli call --csv data/absent.csv

# Call a specific student
python -m app.cli call --student CS2024001

# Test call to a phone number
python -m app.cli call --phone +91XXXXXXXXXX

# Check system status
python -m app.cli status
```

### API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| POST | `/students/import` | Import CSV of absent students |
| GET | `/students` | List all students |
| GET | `/students/{student_id}` | Get student details |
| POST | `/calls/test` | Test call to a phone number |
| POST | `/calls/start/{student_id}` | Start call for one student |
| POST | `/calls/start-all` | Start batch calls |
| GET | `/calls` | List all calls |
| GET | `/calls/{call_id}` | Get call details |
| POST | `/webhooks/zadarma` | Zadarma webhook receiver |
| GET | `/dashboard/stats` | Dashboard statistics |

### Dashboard

Open `http://localhost:8000/dashboard` in your browser for the monitoring dashboard.

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app

# Run specific test
pytest tests/test_csv_loader.py
```

## Webhook Setup

1. Start ngrok: `ngrok http 8000`
2. Copy the HTTPS URL (e.g., `https://abc123.ngrok.io`)
3. Set `PUBLIC_BASE_URL` in `.env`
4. Configure the URL in Zadarma Settings → API → Webhook URL
5. Zadarma will verify the URL by sending `?zd_echo=CODE`
6. The app responds with the code automatically

## Cost / Free-Tier Limitations

| Service | Free Tier | Notes |
|---------|-----------|-------|
| Gemini API | Free tokens on Flash models | Rate limits apply (10-15 RPM) |
| Sarvam AI | ₹100 free credits | ~3.3 hrs STT or ~33K chars TTS |
| Zadarma | Free PBX trial (7 days) | Outbound calls require balance |
| SQLite | Free | No server needed |
| ngrok | Free (URL changes on restart) | Not permanent hosting |

**Estimated cost for 100 students:**
- Sarvam STT: ~₹30 (1 hour of parent audio)
- Sarvam TTS: ~₹15 (5000 chars of responses)
- Zadarma calls: ~$2-5 (100 calls × 1-2 min each to India)
- Gemini: Free (within free tier limits)

## How It Works (Real-Time)

The system uses **PyVoIP** to register as a SIP phone on the Zadarma PBX extension. When a call is initiated:

1. Zadarma calls our SIP extension (auto-answered by PyVoIP)
2. Zadarma simultaneously calls the parent's phone
3. Both parties are connected via RTP audio streaming
4. Parent's audio → Sarvam STT → transcript → Gemini → response → Sarvam TTS → parent hears it

This is a **real-time voice conversation** — no pre-recorded messages, no DTMF input, no human operator.

## Known Limitations

1. **Single call at a time**: SIP phone can handle one call at a time (sequenced)
2. **Telugu only**: Can be extended to other languages
3. **PBX trial**: Free Zadarma PBX expires after 7 days
4. **Network quality**: Voice quality depends on network stability
5. **Audio latency**: ~1-2 second processing delay per turn (STT + Gemini + TTS)

## Security

- All API keys stored in `.env` (never committed)
- Phone number validation (E.164 format)
- Webhook signature verification
- No secrets in logs or frontend
- Input validation on all endpoints

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Zadarma Setup](docs/ZADARMA_SETUP.md)
- [Gemini Setup](docs/GEMINI_SETUP.md)
- [Sarvam Setup](docs/SARVAM_SETUP.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
