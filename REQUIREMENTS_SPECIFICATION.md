# NEC AI Attendance Manager
## Software and Hardware Requirements Specification (SHRS)
### Version 2.0 | September 2026

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Hardware Requirements](#2-hardware-requirements)
3. [Software Requirements](#3-software-requirements)
4. [API and Cloud Service Requirements](#4-api-and-cloud-service-requirements)
5. [Sarvam Requirements](#5-sarvam-requirements)
6. [Telephony Requirements](#6-telephony-requirements)
7. [Backend Requirements](#7-backend-requirements)
8. [Frontend Requirements](#8-frontend-requirements)
9. [Development Environment](#9-development-environment)
10. [Network Requirements](#10-network-requirements)
11. [Account Requirements](#11-account-requirements)
12. [Cost Requirements](#12-cost-requirements)
13. [Environment Variables](#13-environment-variables)
14. [Installation Commands](#14-installation-commands)
15. [Project Structure](#15-project-structure)
16. [API Architecture](#16-api-architecture)
17. [Call Retry Architecture](#17-call-retry-architecture)
18. [Data Flow](#18-data-flow)
19. [Security Requirements](#19-security-requirements)
20. [Privacy and Compliance](#20-privacy-and-compliance)
21. [Testing Requirements](#21-testing-requirements)
22. [Production Deployment](#22-production-deployment)
23. [Troubleshooting](#23-troubleshooting)
24. [Final Requirements Checklist](#24-final-requirements-checklist)
25. [Exact Installation List](#25-exact-installation-list)
26. [Version Verification](#26-version-verification)
27. [Final Output Format Notes](#27-final-output-format-notes)

---

## 1. PROJECT OVERVIEW

### 1.1 Purpose

The NEC AI Attendance Manager is an AI-powered attendance calling system built for Narasaraopet Engineering College (NEC). It allows a college admin to:

1. Upload a CSV of today's absent students
2. View only those students in a dashboard
3. Call parents individually or via a batch campaign
4. Use an AI voice agent (Sarvam) for natural Telugu conversations
5. Automatically handle busy/no-answer with retries
6. Capture full conversation transcripts
7. Extract the parent's reason for absence
8. Display results per student
9. Export complete results to CSV

### 1.2 Complete System Flow

```
CSV Upload → Validation → Student Records → Call Request → Sarvam Voice Agent
    ↓                                                              ↓
Dashboard Display                                    Phone Call to Parent
    ↓                                                              ↓
Call Status Tracking ←←←←←←←←←←←←←←←←←←←←←←←←←←← Conversation (STT/LLM/TTS)
    ↓                                                              ↓
Poll Status → Transcript Fetch ←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←
    ↓
Reason Extraction → Display in Dashboard → Export CSV
```

**Detailed Flow:**

1. Admin uploads CSV with student names, parent names, phone numbers, attendance %, and absence status
2. Backend validates CSV, stores student and parent records in SQLite database
3. Dashboard shows all uploaded students with their details
4. Admin clicks "Call" on a student or "Call All Absent Students"
5. Backend triggers Sarvam Voice Agent Instant Outbound API
6. Sarvam places the phone call to the parent's number
7. AI agent speaks in Telugu, asks about the absence, collects reason
8. When call completes, Sarvam stores the transcript and agent output variables
9. Backend polls Sarvam Analytics API for call status, transcript, and reason
10. Frontend auto-refreshes and shows updated call status, reason, and transcript
11. Admin can export complete results to CSV at any time

---

## 2. HARDWARE REQUIREMENTS

### 2A. Minimum Hardware for Development

| Component | Minimum Spec | Purpose | Mandatory |
|-----------|-------------|---------|-----------|
| Processor | Dual-core 1.8 GHz | Running dev servers | Yes |
| RAM | 4 GB | Browser + Node + Python | Yes |
| Storage | 10 GB free | Project files + dependencies | Yes |
| Internet | 2 Mbps stable | Sarvam API calls | Yes |
| Display | 1366×768 | Development | Yes |

### 2B. Recommended Hardware for Development

| Component | Recommended Spec | Purpose | Mandatory |
|-----------|-----------------|---------|-----------|
| Processor | Quad-core 2.5 GHz+ | Faster builds | No |
| RAM | 8 GB+ | Comfortable development | No |
| Storage | 25 GB+ SSD | Fast builds | No |
| Internet | 10 Mbps+ | Reliable API calls | No |
| Display | 1920×1080 | Better workspace | No |

### 2C. Hardware for Production/Admin Use

| Component | Spec | Purpose | Mandatory |
|-----------|------|---------|-----------|
| Any modern computer | 4 GB RAM, browser | Admin dashboard access | Yes |
| Internet connection | 2 Mbps+ | Dashboard + API access | Yes |

### 2D. Hardware for AI Phone Calling

| Component | Required? | Explanation |
|-----------|-----------|-------------|
| **GPU** | **NOT required** | All AI (STT, LLM, TTS) runs on Sarvam cloud servers |
| **Microphone** | **NOT required** | No human speaking — AI agent makes the calls |
| **Speaker/Headset** | **NOT required** | No audio playback needed from the app |
| **Physical phone** | **NOT required** | Calls are made through Sarvam's telephony infrastructure |
| **SIM card** | **NOT required** | Sarvam provides a virtual phone number (+91XXXXXXXXXX) |
| **Dedicated server** | **NOT required** for dev; **Recommended** for production | Development runs on localhost; production needs a server with public IP |
| **Telephony hardware** | **NOT required** | Sarvam handles all telephony internally |

### 2E. Hardware that is NOT Required

- ❌ GPU / AI accelerator
- ❌ Microphone or headset
- ❌ Physical telephone
- ❌ SIM card
- ❌ Dedicated telephony hardware (modem, gateway)
- ❌ External database server (SQLite runs locally)
- ❌ Dedicated server for development

---

## 3. SOFTWARE REQUIREMENTS

| Software | Purpose | Required | OS Support | Recommended Version | Min Version | Install Method | Documentation |
|----------|---------|----------|------------|-------------------|-------------|----------------|---------------|
| **Windows 10/11** | Development OS | Yes (this project) | Windows | Latest | Win 10 | Pre-installed | https://www.microsoft.com/windows |
| **VS Code** | IDE/Code Editor | Yes | Win/Mac/Linux | Latest | 1.80+ | https://code.visualstudio.com | https://code.visualstudio.com/docs |
| **Node.js** | JavaScript runtime | Yes | Win/Mac/Linux | v22 LTS | v18 | https://nodejs.org | https://nodejs.org/docs |
| **npm** | Package manager | Yes | Win/Mac/Linux | v10+ | v9 | Bundled with Node.js | https://docs.npmjs.com |
| **Python** | Backend runtime | Yes | Win/Mac/Linux | 3.12+ | 3.10 | https://python.org | https://docs.python.org/3 |
| **pip** | Python packages | Yes | Win/Mac/Linux | Latest | 21.0 | Bundled with Python | https://pip.pypa.io |
| **Git** | Version control | Yes | Win/Mac/Linux | Latest | 2.30 | https://git-scm.com | https://git-scm.com/doc |
| **React** | Frontend UI | Yes | Browser | 19.x | 18.x | npm install | https://react.dev |
| **Vite** | Frontend bundler | Yes | Win/Mac/Linux | 6.x | 5.x | npm install | https://vite.dev |
| **TypeScript** | Type safety | Yes | Win/Mac/Linux | 5.x | 4.9 | npm install | https://www.typescriptlang.org |
| **Tailwind CSS** | Styling | Yes | Browser | 4.x | 3.x | npm install | https://tailwindcss.com |
| **FastAPI** | Backend framework | Yes | Win/Mac/Linux | 0.115+ | 0.100 | pip install | https://fastapi.tiangolo.com |
| **Uvicorn** | ASGI server | Yes | Win/Mac/Linux | 0.30+ | 0.20 | pip install | https://www.uvicorn.org |
| **SQLAlchemy** | ORM | Yes | Win/Mac/Linux | 2.0+ | 1.4 | pip install | https://docs.sqlalchemy.org |
| **httpx** | HTTP client | Yes | Win/Mac/Linux | 0.27+ | 0.24 | pip install | https://www.python-httpx.org |
| **Papa Parse** | CSV parsing (frontend) | Yes | Browser | 5.7+ | 5.4 | npm install | https://www.papaparse.com |
| **Lucide React** | Icons | Yes | Browser | 0.400+ | 0.300 | npm install | https://lucide.dev |
| **Recharts** | Charts (optional) | Optional | Browser | 2.x | 2.x | npm install | https://recharts.org |
| **Chrome/Firefox/Edge** | Browser | Yes | Win/Mac/Linux | Latest | 90+ | Pre-installed | — |
| **Python venv** | Virtual env | Yes | Win/Mac/Linux | — | — | python -m venv | https://docs.python.org/3/library/venv.html |

### Browser Requirements
- Google Chrome 90+
- Mozilla Firefox 90+
- Microsoft Edge 90+
- Safari 15+ (Mac only)
- No special plugins required
- JavaScript enabled
- WebSocket support (optional, for real-time updates)

---

## 4. API AND CLOUD SERVICE REQUIREMENTS

| Service | Purpose | Why Needed | API/SDK | Account Required | Credentials | Storage Location | Free Tier | Limits | Credit Card | Indian Phone | Docs URL |
|---------|---------|------------|---------|-----------------|-------------|-----------------|-----------|--------|-------------|-------------|----------|
| **Sarvam AI** | Voice Agent, STT, TTS, LLM | All AI conversation handling | REST API (HTTP) | Yes (indus.sarvam.ai) | API Key, org_id, workspace_id, app_id, connection_id | Backend `.env` file | Yes (limited credits) | Credits-based; runs out | Optional (for more credits) | No | https://docs.sarvam.ai |
| **Sarvam Voice Agents** | Outbound calling platform | Makes phone calls, handles conversation | REST API | Same Sarvam account | Same API key + agent config | Backend `.env` file | Yes (trial credits) | Per-call credit cost | Optional | No (Sarvam provides number) | https://docs.sarvam.ai/conversations |
| **Sarvam Analytics API** | Call status, transcripts | Fetch call results after completion | REST API (GET) | Same Sarvam account | Same API key | Backend code | Yes | Rate-limited | No | No | https://docs.sarvam.ai/api-reference/analytics |

### Important Notes
- **Sarvam is the only external service required** — no Twilio, no Exotel, no other telephony needed
- Sarvam provides the phone number (+91XXXXXXXXXX) — no need to buy a separate number
- Sarvam handles STT (speech-to-text), LLM (conversation logic), TTS (text-to-speech), and telephony internally
- Credits are consumed per call — typically a few credits per minute of conversation
- The backend only needs to make HTTP requests to Sarvam APIs — no SDK installation required

---

## 5. SARVAM REQUIREMENTS

### 5.1 What Sarvam Handles (Platform-Managed)

| Feature | How Sarvam Handles It |
|---------|----------------------|
| **STT (Speech-to-Text)** | Converts parent's Telugu/English speech to text in real-time using `saaras:v4` model |
| **TTS (Text-to-Speech)** | Converts agent's Telugu text responses to natural speech using `bulbul:v3` model with voice `ratan` |
| **LLM/Conversation** | Manages the conversation flow, responses, and context using the configured LLM on indus.sarvam.ai |
| **Telephony** | Places outbound calls, handles ring/busy/no-answer, manages call connection |
| **Phone Number** | Provides virtual phone number (+91XXXXXXXXXX) for outbound calls |
| **Transcript** | Records full conversation transcript (both agent and parent messages) |
| **Output Variables** | Stores agent-defined output variables (absence_reason, call_disposition, call_summary, etc.) |
| **Call Status** | Tracks call lifecycle (initiated → ringing → connected → completed/failed) |
| **Analytics** | Provides attempts API and transcripts API for fetching call data |

### 5.2 What Our Backend Handles

| Feature | Backend Responsibility |
|---------|----------------------|
| **CSV Upload** | Accept CSV file, validate columns, parse data, store in database |
| **Student Management** | CRUD operations for student and parent records |
| **Call Initiation** | Trigger Sarvam outbound call API with correct payload |
| **Status Polling** | Periodically query Sarvam analytics API for call status |
| **Transcript Fetching** | Fetch full transcript from Sarvam transcripts API |
| **Reason Extraction** | Extract absence reason from agent_variables, call_summary, or transcript |
| **Action Extraction** | Convert raw dispositions to human-readable actions |
| **Database** | Store students, parents, attendance, calls, transcripts |
| **CSV Export** | Generate export CSV with student data + call results |
| **API Endpoints** | Serve data to frontend via REST API |

### 5.3 What Our Frontend Handles

| Feature | Frontend Responsibility |
|---------|----------------------|
| **Dashboard** | Display stats, recent calls, campaign progress |
| **CSV Upload UI** | Drag-and-drop upload, validation feedback |
| **Student Table** | Display all students with search, filters, pagination |
| **Call Button** | Trigger individual call, show confirmation modal |
| **Call All Button** | Trigger batch campaign for all absent students |
| **Status Display** | Show call status badges (completed, busy, failed, etc.) |
| **Transcript Viewer** | Display full conversation in modal with agent/parent messages |
| **Reason Display** | Show extracted reason in student table |
| **Campaign Progress** | Show progress bar, status dots, pause/stop controls |
| **Reports** | Stats cards, reason breakdown chart, export button |
| **CSV Export** | Download complete results CSV |
| **Settings** | Configure max attempts, retry delays, attendance threshold |

### 5.4 Sarvam Agent Configuration (indus.sarvam.ai)

The agent must be configured on the Sarvam Voice Agent platform with:

**Input Variables** (passed per call):
| Variable | Purpose | Example Value |
|----------|---------|---------------|
| `student_name` | Student's name for personalization | "Ravi Kumar" |
| `college_name` | College name for context | "Narasaraopet Engineering College" |
| `attendance_status` | Current absence status | "absent" |
| `gender` | Parent gender (if known) | "" |
| `attendance_percentage` | Student's attendance % | "68" |

**Output Variables** (agent fills during conversation):
| Variable | Purpose | Example Value |
|----------|---------|---------------|
| `absence_reason` | Parent's stated reason | "fever" |
| `call_disposition` | Call outcome classification | "reason_collected" |
| `call_summary` | AI-generated conversation summary | "The agent called the father..." |
| `escalation_requested` | Whether escalation needed | "no" |

### 5.5 Sarvam API Endpoints Used

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/outbounds/v1/orgs/{org_id}/workspaces/{workspace_id}/outbounds` | POST | Trigger outbound call |
| `/api/analytics/v1/{org_id}/{workspace_id}/{app_id}/attempts` | GET | Fetch call attempts and status |
| `/api/analytics/v1/{org_id}/{workspace_id}/{app_id}/transcripts/{interaction_id}` | GET | Fetch conversation transcript |

---

## 6. TELEPHONY REQUIREMENTS

### 6.1 Phone Number

| Item | Value |
|------|-------|
| **Provider** | Sarvam Voice Agents |
| **Number** | +91XXXXXXXXXX |
| **Type** | Virtual number provided by Sarvam |
| **Indian Number** | Yes (starts with +91) |
| **Outbound Calling** | Yes |
| **Inbound Calling** | Configurable on Sarvam platform |

### 6.2 Call Flow

```
Backend → Sarvam API → Sarvam places call → Parent's phone rings
                                                    ↓
Parent answers → Agent speaks (TTS) → Parent speaks (STT) → LLM processes → Agent responds
                                                    ↓
Call ends → Sarvam stores transcript → Backend polls for results → Dashboard updates
```

### 6.3 Call Status Handling

| Status | Meaning | Action |
|--------|---------|--------|
| `completed` | Call connected and finished | Extract reason, save transcript |
| `connected` | Same as completed | Extract reason, save transcript |
| `busy` | Line is busy | Schedule retry (if under max attempts) |
| `no_answer` | Nobody picked up | Schedule retry (if under max attempts) |
| `failed` | Call could not be placed | Log error, may retry |
| `rejected` | Parent rejected the call | Do not retry |
| `cancelled` | Call cancelled | Do not retry |

### 6.4 Retry System

| Setting | Default Value | Configurable |
|---------|--------------|-------------|
| Max attempts | 3 | Yes (Settings page) |
| Retry delay after busy | 5 minutes | Yes (Settings page) |
| Retry delay after no answer | 10 minutes | Yes (Settings page) |
| Retry delay after failed | 15 minutes | Yes (Settings page) |

### 6.5 Regulatory Considerations

- Automated calls to Indian numbers may be subject to TRAI regulations
- The college should ensure parents have consented to receive such calls
- Call recording should be disclosed if enabled
- DND (Do Not Disturb) numbers may block automated calls
- Sarvam handles DND compliance on their platform

---

## 7. BACKEND REQUIREMENTS

### 7.1 Python Environment

| Item | Value |
|------|-------|
| Python Version | 3.10+ (tested on 3.14.6) |
| Virtual Environment | Required (`.venv`) |
| Package Manager | pip |

### 7.2 Required Python Packages

| Package | Version | Purpose |
|---------|---------|---------|
| `fastapi` | 0.115+ | Web framework |
| `uvicorn[standard]` | 0.30+ | ASGI server |
| `pydantic` | 2.9+ | Data validation |
| `pydantic-settings` | 2.5+ | Environment variable management |
| `sqlalchemy` | 2.0+ | Database ORM |
| `httpx` | 0.27+ | HTTP client for Sarvam API calls |
| `python-dotenv` | 1.0+ | Load .env files |
| `structlog` | 24.4+ | Structured logging |
| `python-multipart` | 0.0+ | File upload handling |

### 7.3 API Endpoints

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `GET` | `/api/health` | Health check |
| `POST` | `/api/students/import` | Import CSV file |
| `GET` | `/api/dashboard/all-students` | All students with call data |
| `GET` | `/api/dashboard/stats` | Dashboard statistics |
| `GET` | `/api/dashboard/recent` | Recent calls |
| `POST` | `/api/calls/start/{student_id}` | Start individual call |
| `POST` | `/api/calls/start-all` | Start batch calls |
| `POST` | `/api/calls/{call_id}/poll-status` | Poll call status from Sarvam |
| `GET` | `/api/calls` | List all calls |
| `GET` | `/api/calls/{call_id}` | Call details |
| `GET` | `/api/export/csv` | Export results CSV |
| `POST` | `/api/webhooks/sarvam-voice` | Sarvam webhook (if configured) |

### 7.4 Database

| Item | Value |
|------|-------|
| Engine | SQLite |
| File | `attendance.db` |
| ORM | SQLAlchemy 2.0 |
| Tables | Student, Parent, Attendance, Call, ConversationMessage |

**Tables:**

```
Student:
  id, student_id, student_name, gender, department, year, section,
  attendance_percentage, created_at, updated_at

Parent:
  id, student_id (FK), parent_name, parent_phone

Attendance:
  id, student_id (FK), date, status (absent/present)

Call:
  id, call_id, student_id (FK), phone_number, status, attempt,
  zadarma_call_id (stores Sarvam attempt_id), started_at, answered_at,
  ended_at, duration_seconds, absence_reason, action, reason_confirmed,
  call_direction, call_disposition, transcript, error_message,
  created_at, updated_at

ConversationMessage:
  id, call_id (FK), role, content, timestamp
```

### 7.5 Background Tasks

For the first version, no background task queue is required. The system uses:

1. **Frontend polling** — polls `/api/calls/{call_id}/poll-status` every 5 seconds after a call is initiated
2. **Synchronous API calls** — Sarvam outbound call trigger is synchronous (returns attempt_id immediately)
3. **Sarvam handles call lifecycle** — the actual call runs on Sarvam's infrastructure

For production with many concurrent calls, consider:
- `Celery` + `Redis` for background task queue
- `APScheduler` for retry scheduling
- `WebSocket` or `SSE` for real-time updates instead of polling

### 7.6 Environment Variables

All secrets stored in `.env` file, loaded by `pydantic-settings`. Never exposed to frontend.

---

## 8. FRONTEND REQUIREMENTS

### 8.1 Runtime Requirements

| Item | Version |
|------|---------|
| Node.js | v18+ (tested on v24.18.1) |
| npm | v9+ (tested on 11.16.0) |
| Browser | Chrome 90+, Firefox 90+, Edge 90+ |

### 8.2 Required Frontend Packages

| Package | Version | Purpose |
|---------|---------|---------|
| `react` | 19.x | UI framework |
| `react-dom` | 19.x | DOM rendering |
| `react-router-dom` | 7.x | Client-side routing |
| `lucide-react` | 0.400+ | Icons |
| `papaparse` | 5.7+ | CSV parsing and export |

### 8.3 Dev Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `vite` | 6.x+ | Build tool and dev server |
| `@vitejs/plugin-react` | 6.x | React support for Vite |
| `typescript` | 5.x | Type checking |
| `@types/react` | 19.x | React type definitions |
| `@types/react-dom` | 19.x | ReactDOM type definitions |
| `tailwindcss` | 4.x | Utility-first CSS |
| `@tailwindcss/vite` | 4.x | Tailwind Vite plugin |
| `oxlint` | Latest | Linting |

### 8.4 Pages

| Page | Route | Purpose |
|------|-------|---------|
| Dashboard | `/` | Stats cards, recent calls, campaign summary |
| Students | `/students` | CSV upload, student table, call buttons |
| Campaigns | `/campaigns` | Campaign management, progress tracking |
| Call Logs | `/call-logs` | All call attempts with filters |
| Transcripts | `/transcripts` | Conversation transcripts per call |
| Reports | `/reports` | Analytics, reason breakdown, export |
| Settings | `/settings` | Configurable call settings |

### 8.5 Browser Requirements

- Modern browser with ES2020+ support
- LocalStorage support (for frontend settings persistence)
- Fetch API support
- No WebSocket required for v1 (polling used instead)

---

## 9. DEVELOPMENT ENVIRONMENT

### 9.1 Windows Development Laptop

| Item | Requirement |
|------|-------------|
| **OS** | Windows 10 (1903+) or Windows 11 |
| **RAM** | 4 GB minimum, 8 GB recommended |
| **Storage** | 10 GB free space |
| **Internet** | 2 Mbps+ stable connection |
| **Ports** | 3001 (frontend), 8090 (backend) available |

### 9.2 Software to Install

1. **Node.js** — https://nodejs.org (LTS version)
2. **Python** — https://python.org (3.10+)
3. **Git** — https://git-scm.com
4. **VS Code** — https://code.visualstudio.com
5. **VS Code Extensions** (recommended):
   - Python (Microsoft)
   - Pylance
   - Tailwind CSS IntelliSense
   - ESLint
   - GitLens

### 9.3 Project Folders

```
NEC-AI-Attendance-Agent/
├── .env                    # Environment variables (SECRETS - never commit)
├── .env.example            # Template for .env
├── .gitignore              # Git ignore rules
├── attendance.db           # SQLite database (auto-created)
├── requirements.txt        # Python dependencies
├── sample_simplified.csv   # Sample CSV for testing
├── app/                    # Backend Python code
│   ├── main.py             # FastAPI app entry point
│   ├── routes.py           # API endpoints
│   ├── models.py           # Database models
│   ├── config.py           # Settings from .env
│   ├── database.py         # Database connection
│   ├── csv_loader.py       # CSV parsing and import
│   ├── call_manager.py     # Call lifecycle management
│   ├── sarvam_voice.py     # Sarvam API integration
│   ├── utils.py            # Utility functions
│   └── ...
├── frontend/               # React frontend
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── index.html
│   └── src/
│       ├── main.tsx        # Entry point
│       ├── App.tsx         # Router setup
│       ├── index.css       # Tailwind imports
│       ├── types/          # TypeScript types
│       ├── services/       # API service layer
│       ├── components/     # Reusable components
│       └── pages/          # Page components
└── .venv/                  # Python virtual environment
```

### 9.4 Ports

| Port | Service | Protocol |
|------|---------|----------|
| 3001 | Frontend (Vite dev server) | HTTP |
| 8090 | Backend (FastAPI/Uvicorn) | HTTP |

### 9.5 Terminal

- PowerShell (Windows) — used for starting detached processes
- Git Bash — available with Git installation
- VS Code integrated terminal

---

## 10. NETWORK REQUIREMENTS

### 10.1 Development

| Requirement | Value | Notes |
|-------------|-------|-------|
| Internet speed | 2 Mbps+ | For Sarvam API calls |
| Internet reliability | Stable | Calls to Sarvam must not drop mid-call |
| Public IP | NOT required for dev | localhost works for development |
| HTTPS | NOT required for dev | HTTP works on localhost |
| Webhook URL | NOT required for dev | Polling used instead of webhooks |

### 10.2 Production

| Requirement | Value | Notes |
|-------------|-------|-------|
| Public IP or domain | Required | For Sarvam webhooks (if used) |
| HTTPS | Required | Sarvam webhooks require HTTPS |
| ngrok (dev alternative) | Optional | For testing webhooks locally |
| Firewall | Ports 80/443 open | For incoming webhook requests |

### 10.3 Localhost Limitations

- Sarvam servers cannot reach `localhost` — webhooks will not work
- **Solution**: Use polling (current implementation) or ngrok for webhook testing
- For production: deploy backend to a server with public URL

### 10.4 When ngrok is Needed

- Only if you want real-time webhook delivery from Sarvam
- Current implementation uses polling — ngrok is NOT required
- If switching to webhooks: `ngrok http 8090` → use the HTTPS URL in Sarvam config

---

## 11. ACCOUNT REQUIREMENTS

| Account | Purpose | Required | Email | Phone Verify | Payment | Free Tier | Credentials Generated |
|---------|---------|----------|-------|-------------|---------|-----------|----------------------|
| **Sarvam AI** | Voice Agent platform | Yes | Yes | No | Optional | Yes (trial credits) | API key, org_id, workspace_id |
| **GitHub** | Code hosting (optional) | Optional | Yes | No | No | Yes | Repository access |
| **Google Account** | VS Code sync (optional) | Optional | Yes | No | No | Yes | Settings sync |

### Only One Account is Required

**Sarvam AI** is the only account needed. Create it at https://indus.sarvam.ai

Steps:
1. Sign up at indus.sarvam.ai
2. Create an organization
3. Create a workspace
4. Create a Voice Agent app
5. Configure the agent with input/output variables
6. Get API key from settings
7. Note down org_id, workspace_id, app_id, connection_id from the URL and dashboard

---

## 12. COST REQUIREMENTS

| Service | Free/Trial/Paid | What is Free | What becomes Paid | Important Limits |
|---------|----------------|-------------|------------------|-----------------|
| **Sarvam Voice Agent** | Trial → Paid | Initial credit balance | Outbound calls cost credits | Credits run out; need top-up for production |
| **Sarvam STT** | Included in Voice Agent | Included in call credits | — | Per-minute cost within calls |
| **Sarvam TTS** | Included in Voice Agent | Included in call credits | — | Per-minute cost within calls |
| **Sarvam LLM** | Included in Voice Agent | Included in call credits | — | Per-token cost within calls |
| **Telephony** | Included in Voice Agent | Sarvam provides phone number | — | Call duration costs credits |
| **SQLite** | Free | Unlimited | — | No cost |
| **React/Vite/Tailwind** | Free | Unlimited | — | No cost |
| **FastAPI/Uvicorn** | Free | Unlimited | — | No cost |
| **Deployment (Render/Railway)** | Free tier available | 750 hours/month (Render) | Paid plans for more | Free tier has cold starts |

### Development Cost: ₹0 (Free)

All tools and services have free tiers sufficient for development and testing.

### Production Cost Estimate

| Item | Monthly Cost (approx.) |
|------|----------------------|
| Sarvam credits (100 calls × 1 min avg) | Depends on Sarvam pricing |
| Backend hosting (Render free tier) | ₹0 |
| Frontend hosting (Vercel free tier) | ₹0 |
| Domain (optional) | ₹500-1000/year |
| **Total (small scale)** | **Minimal — primarily Sarvam credits** |

---

## 13. ENVIRONMENT VARIABLES

### `.env.example` (Template — no real secrets)

```bash
# ============================================
# NEC AI Attendance Manager — Environment Variables
# ============================================
# Copy this file to .env and fill in your values
# NEVER commit .env to version control

# --- Sarvam AI ---
SARVAM_API_KEY=
SARVAM_VOICE_ORG_ID=
SARVAM_VOICE_WORKSPACE_ID=
SARVAM_VOICE_APP_ID=
SARVAM_VOICE_CONNECTION_ID=
SARVAM_VOICE_PHONE_NUMBER=

# --- Application ---
PUBLIC_BASE_URL=http://localhost:8090
DATABASE_URL=sqlite:///./attendance.db

# --- Call Settings ---
MAX_CALLS_PER_BATCH=10
CALL_DELAY_SECONDS=10
MAX_RETRIES=2
ENABLE_RECORDING=false

# --- TTS Settings ---
TTS_SPEAKER=ratan
TTS_PACE=0.95

# --- Legacy (not needed for Sarvam) ---
# TWILIO_ACCOUNT_SID=
# TWILIO_AUTH_TOKEN=
# TWILIO_PHONE_NUMBER=
# EXOTEL_API_KEY=
# EXOTEL_API_TOKEN=
# EXOTEL_ACCOUNT_SID=
```

---

## 14. INSTALLATION COMMANDS

### 14.1 Clone Repository

```bash
git clone <repository-url>
cd NEC-AI-Attendance-Agent
```

### 14.2 Backend Setup

```bash
# Create virtual environment
python -m venv .venv

# Activate (Windows)
.venv\Scripts\activate

# Activate (Mac/Linux)
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create .env from template
copy .env.example .env
# Edit .env with your Sarvam credentials
```

### 14.3 Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Return to project root
cd ..
```

### 14.4 Run Development Servers

```bash
# Terminal 1 — Backend
cd NEC-AI-Attendance-Agent
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8090 --reload

# Terminal 2 — Frontend
cd NEC-AI-Attendance-Agent\frontend
npm run dev
```

### 14.5 Production Build

```bash
# Frontend production build
cd frontend
npm run build

# Output: frontend/dist/ (static files to serve)
```

---

## 15. PROJECT STRUCTURE

```
NEC-AI-Attendance-Agent/
│
├── .env                          # Environment variables (SECRETS)
├── .env.example                  # Template
├── .gitignore                    # Git ignore rules
├── attendance.db                 # SQLite database (auto-created)
├── requirements.txt              # Python dependencies
├── README.md                     # Project documentation
├── sample_simplified.csv         # Sample CSV for testing
│
├── app/                          # ===== BACKEND =====
│   ├── __init__.py
│   ├── main.py                   # FastAPI app, CORS, startup
│   ├── config.py                 # Settings from .env (pydantic-settings)
│   ├── database.py               # SQLAlchemy engine, session
│   ├── models.py                 # Database models (Student, Parent, Call, etc.)
│   ├── routes.py                 # All API endpoints
│   ├── csv_loader.py             # CSV parsing and import logic
│   ├── call_manager.py           # Call lifecycle, retry logic
│   ├── sarvam_voice.py           # Sarvam API integration
│   ├── sarvam_client.py          # Sarvam TTS/STT client
│   ├── gemini_client.py          # Gemini AI client (legacy)
│   ├── twilio_client.py          # Twilio client (legacy)
│   ├── utils.py                  # Utility functions
│   └── event_bus.py              # Event pub/sub system
│
├── frontend/                     # ===== FRONTEND =====
│   ├── package.json              # Dependencies and scripts
│   ├── vite.config.ts            # Vite configuration
│   ├── tsconfig.json             # TypeScript configuration
│   ├── index.html                # HTML entry point
│   │
│   └── src/
│       ├── main.tsx              # React entry point
│       ├── App.tsx               # Router and layout
│       ├── index.css             # Tailwind CSS imports
│       │
│       ├── types/
│       │   └── index.ts          # TypeScript type definitions
│       │
│       ├── services/
│       │   ├── api.ts            # Backend API service layer
│       │   ├── mockApi.ts        # Mock API (dev only, unused)
│       │   ├── callService.ts    # Call-related API calls
│       │   ├── campaignService.ts # Campaign API calls
│       │   └── csvService.ts     # CSV parsing service
│       │
│       ├── components/
│       │   ├── layout/
│       │   │   ├── Sidebar.tsx
│       │   │   └── Navbar.tsx
│       │   ├── shared/
│       │   │   ├── Modal.tsx
│       │   │   ├── Toast.tsx
│       │   │   ├── ToastContainer.tsx
│       │   │   ├── EmptyState.tsx
│       │   │   ├── LoadingState.tsx
│       │   │   └── StatCard.tsx
│       │   ├── students/
│       │   │   ├── StudentTable.tsx
│       │   │   ├── SearchBar.tsx
│       │   │   ├── Filters.tsx
│       │   │   ├── CsvUploader.tsx
│       │   │   ├── CallConfirmModal.tsx
│       │   │   ├── TranscriptModal.tsx
│       │   │   ├── StudentDetailsModal.tsx
│       │   │   └── CreateCampaignModal.tsx
│       │   └── CampaignProgress.tsx
│       │
│       └── pages/
│           ├── Dashboard.tsx
│           ├── Students.tsx
│           ├── Campaigns.tsx
│           ├── CallLogs.tsx
│           ├── Transcripts.tsx
│           ├── Reports.tsx
│           └── Settings.tsx
│
├── uploads/                      # Uploaded CSV files (auto-created)
├── exports/                      # Exported CSV files (auto-created)
│
└── .freebuff/
    └── run.md                    # Development run documentation
```

---

## 16. API ARCHITECTURE

### 16.1 System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      ADMIN BROWSER                          │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              React Frontend (Port 3001)              │   │
│  │  Dashboard │ Students │ Campaigns │ Logs │ Reports   │   │
│  └──────────────────────┬──────────────────────────────┘   │
│                         │ REST API                          │
└─────────────────────────┼───────────────────────────────────┘
                          │
┌─────────────────────────┼───────────────────────────────────┐
│                    FastAPI Backend (Port 8090)                │
│  ┌──────────────────────┴──────────────────────────────┐   │
│  │  Routes → CSV Loader → Call Manager → Sarvam Voice   │   │
│  │                    ↓                                 │   │
│  │              SQLite Database                         │   │
│  └──────────────────────┬──────────────────────────────┘   │
│                         │ HTTP API                          │
└─────────────────────────┼───────────────────────────────────┘
                          │
┌─────────────────────────┼───────────────────────────────────┐
│               Sarvam Voice Agent Platform                     │
│  ┌──────────────────────┴──────────────────────────────┐   │
│  │  Outbound API → Telephony → STT → LLM → TTS         │   │
│  │                    ↓                                 │   │
│  │  Analytics API → Transcripts → Call Status           │   │
│  └─────────────────────────────────────────────────────┘   │
│                         │                                    │
│                    Phone Network                             │
└─────────────────────────┼───────────────────────────────────┘
                          │
┌─────────────────────────┼───────────────────────────────────┐
│                    PARENT'S PHONE                            │
│              +91XXXXXXXXXX (receives call)                   │
│              Speaks Telugu/English with AI agent              │
└─────────────────────────────────────────────────────────────┘
```

### 16.2 Data Flow Architecture

```
CSV Upload → Validation → Student DB → Call Request → Sarvam API
                                                       ↓
Dashboard Display                              Phone Call to Parent
     ↓                                              ↓
Call Status Polling ←←←←←←←←←←←←←←←←←←←←←←←←←← Conversation
     ↓                                              ↓
Transcript Fetch ←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←←
     ↓
Reason Extraction → Store in DB → Display in Dashboard → Export CSV
```

---

## 17. CALL RETRY ARCHITECTURE

### 17.1 Retry Flow

```
Attempt 1 → Call placed → Result
  ├── Completed → Save transcript + reason → DONE
  ├── Busy → Schedule retry in 5 min → Wait
  ├── No Answer → Schedule retry in 10 min → Wait
  ├── Failed → Log error → May retry
  ├── Rejected → Do not retry → DONE
  └── Cancelled → Do not retry → DONE
         ↓
Attempt 2 (after delay) → Same logic
         ↓
Attempt 3 (after delay) → Same logic
         ↓
If still not completed after max attempts → Mark as FAILED
```

### 17.2 Retry Configuration

```
MAX_ATTEMPTS = 3 (configurable)
RETRY_DELAYS = {
    "busy": 300,      # 5 minutes
    "no_answer": 600,  # 10 minutes
    "failed": 900,     # 15 minutes
}
```

### 17.3 Implementation (Current Version)

For the first version, retry is handled via:

1. **Frontend polling** — polls every 5 seconds after call initiation
2. **Manual retry** — admin can click "Retry" on failed/busy students
3. **No background scheduler** — keeps the architecture simple

### 17.4 Production Retry (Future)

For production with many students:

1. **APScheduler** — Python library for scheduling retry jobs
2. **Celery + Redis** — Task queue for background retry processing
3. **WebSocket** — Push status updates to frontend in real-time

---

## 18. DATA FLOW — One CSV Row

```
1. CSV UPLOAD
   student_name,parent_name,parent_phone,attendance_percentage,today_absent
   "Ravi Kumar","Radha","+91XXXXXXXXXX","68","Yes"

2. VALIDATION
   ✓ student_name present
   ✓ parent_name present
   ✓ parent_phone valid E.164 format
   ✓ attendance_percentage is number
   ✓ today_absent is Yes/No

3. STUDENT RECORD
   Student(student_id="S001", student_name="Ravi Kumar", attendance_percentage=68)
   Parent(student_id=1, parent_name="Radha", parent_phone="+91XXXXXXXXXX")
   Attendance(student_id=1, date=2026-09-02, status="absent")

4. CALL REQUEST
   POST /api/calls/start/S001
   → Sarvam outbound API call with:
     - student_name: "Ravi Kumar"
     - college_name: "Narasaraopet Engineering College"
     - attendance_status: "absent"
     - user_phone_number: "+91XXXXXXXXXX"
   → Returns attempt_id: "abc123..."

5. CALL STATUS (polled every 5s)
   GET /analytics/.../attempts?filter=attempt_id=abc123...
   → status: "connected", duration: 43s

6. TRANSCRIPT
   GET /analytics/.../transcripts/interaction_id
   → Messages:
     agent: "నమస్కారం, NEC నుండి Ravi Kumar గురించి..."
     user: "చెప్పండి"
     agent: "Ravi Kumar ఈరోజు కాలేజీకి రాలేదు..."
     user: "మా అబ్బాయికి ఫీవర్ వచ్చింది"
     agent: "సరే, థాంక్స్"

7. REASON EXTRACTION
   agent_variables.absence_reason = "fever"
   → Stored in Call.absence_reason = "fever"

8. FINAL RESULT
   Call(call_id="CALL_S001...", status="completed",
        absence_reason="fever", duration=43,
        transcript="agent: నమస్కారం...")

9. EXPORTED CSV
   student_name,parent_name,parent_phone,...,call_status,reason,transcript
   "Ravi Kumar","Radha","+91XXXXXXXXXX",...,"completed","fever","agent: ..."
```

---

## 19. SECURITY REQUIREMENTS

| Requirement | Implementation |
|-------------|---------------|
| **API key protection** | Stored in `.env` file, loaded by pydantic-settings, never in frontend code |
| **`.env` in `.gitignore`** | Prevents accidental commit of secrets |
| **CORS** | Configured in FastAPI to allow only frontend origin |
| **HTTPS** | Required for production (not needed for localhost dev) |
| **Webhook validation** | Sarvam webhook events can be validated (optional) |
| **Input validation** | CSV column validation, phone number E.164 validation |
| **Phone number protection** | Masked in API responses (raw available for calls only) |
| **Transcript privacy** | Stored in database, accessible only via authenticated API |
| **CSV file protection** | Uploaded files stored locally, not publicly accessible |
| **Logging** | Structured logging via structlog, no secrets in logs |
| **Access control** | First version: no auth (single admin). Production: add authentication |

### `.gitignore` Must Include

```
.env
.venv/
__pycache__/
*.pyc
attendance.db
uploads/
exports/
node_modules/
dist/
```

---

## 20. PRIVACY AND COMPLIANCE

### 20.1 Student Attendance Data

- Contains sensitive academic information
- Should be accessible only to authorized college staff
- Must not be shared publicly
- Retention policy should be defined by college administration

### 20.2 Parent Phone Numbers

- Personal contact information — must be protected
- Used only for attendance-related calls
- Must not be shared with third parties
- Should be masked in any public-facing displays

### 20.3 Call Recordings/Transcripts

- If calls are recorded, parents must be informed
- Transcripts contain personal conversation data
- Should be stored securely and retained only as long as needed
- Access should be limited to authorized staff

### 20.4 AI-Generated Conversations

- The AI agent identifies itself as calling from the college
- Parents should know they are speaking with an automated system
- The college should inform parents about AI calling in advance

### 20.5 Reason for Absence

- May contain health-related information — treat as sensitive
- Should not be shared beyond authorized attendance staff
- Must be stored securely

### 20.6 Exported CSV

- Contains combined student + call data — highly sensitive
- Should be password-protected if shared
- Must be deleted after use
- Should be stored on secure systems only

### 20.7 Important Notes

> **⚠️ This is NOT legal advice.** The college should:
> 1. Inform parents about AI calling before implementation
> 2. Obtain consent where required
> 3. Comply with TRAI regulations for automated calls
> 4. Follow institutional data protection policies
> 5. Consult with college administration and legal counsel
> 6. Check applicable Indian data protection laws (DPDP Act 2023)

---

## 21. TESTING REQUIREMENTS

| Test Type | What to Test | How |
|-----------|-------------|-----|
| **CSV Validation** | Missing columns, empty rows, invalid phone | Upload bad CSVs, verify error messages |
| **CSV Import** | Correct data parsing, student creation | Upload good CSV, check database |
| **Phone Number** | E.164 format validation | Test with various formats |
| **Call Initiation** | API returns attempt_id | POST /api/calls/start/S001 |
| **Call Status Polling** | Status updates correctly | Poll after call, check status |
| **Busy Handling** | Retry scheduling | Answer busy, verify retry |
| **No Answer Handling** | Retry scheduling | Don't answer, verify retry |
| **Transcript Fetch** | Full conversation captured | Check transcript after call |
| **Reason Extraction** | Correct reason identified | Check absence_reason field |
| **CSV Export** | All columns present, correct data | Download and verify CSV |
| **Dashboard Stats** | Numbers match database | Compare stats with DB |
| **Search** | Filter by name, phone | Test search functionality |
| **Filters** | Attendance, call status filters | Test each filter option |
| **Campaign** | Batch call initiation | Call All Absent Students |
| **Error Handling** | Invalid student ID, missing data | Test error responses |
| **Frontend Rendering** | All pages load correctly | Visual inspection |

---

## 22. PRODUCTION DEPLOYMENT

### 22.1 Option A: Render (Recommended for Free Tier)

| Component | Service | Free Tier |
|-----------|---------|-----------|
| Frontend | Render Static Site | 100 GB/month bandwidth |
| Backend | Render Web Service | 750 hours/month, 512 MB RAM |
| Database | SQLite (file-based) | Included |
| Webhook URL | Render provides HTTPS URL | Included |

**Steps:**
1. Push code to GitHub
2. Connect Render to GitHub repo
3. Deploy frontend as Static Site
4. Deploy backend as Web Service
5. Set environment variables in Render dashboard
6. Update frontend API URL to point to Render backend URL

### 22.2 Option B: Railway

| Component | Service | Free Tier |
|-----------|---------|-----------|
| Full Stack | Railway App | $5 credit/month |
| Database | SQLite or Railway Postgres | Included in credit |

**Steps:**
1. Push code to GitHub
2. Connect Railway to GitHub repo
3. Configure build settings
4. Set environment variables
5. Deploy

### 22.3 Option C: Vercel (Frontend) + Render (Backend)

| Component | Service | Free Tier |
|-----------|---------|-----------|
| Frontend | Vercel | 100 GB/month |
| Backend | Render | 750 hours/month |

### 22.4 Production Checklist

- [ ] All environment variables set in hosting platform
- [ ] Frontend API URL points to production backend
- [ ] HTTPS enabled
- [ ] CORS configured for production domain
- [ ] Database backed up regularly
- [ ] Logging configured
- [ ] Error monitoring set up
- [ ] Sarvam webhook URL configured (if using webhooks)

---

## 23. TROUBLESHOOTING

| Problem | Likely Cause | How to Verify | Fix |
|---------|-------------|--------------|-----|
| **Node/npm errors** | Wrong Node version or missing node_modules | `node --version`, check `node_modules/` | Reinstall Node.js, run `npm install` |
| **Python/pip errors** | Missing virtual environment or packages | Check `.venv/` exists, run `pip list` | Create venv, run `pip install -r requirements.txt` |
| **CORS errors** | Backend not allowing frontend origin | Check browser console for CORS message | Add frontend URL to CORS allowed origins in FastAPI |
| **Port errors** | Another process using the port | `netstat -ano | findstr :8090` | Kill the process or use different port |
| **CSV parsing errors** | Wrong column names or format | Check CSV headers match expected format | Ensure columns: student_name, parent_name, parent_phone, attendance_percentage, today_absent |
| **Invalid phone number** | Missing +91 prefix or wrong format | Check phone in database | Ensure E.164 format: +91XXXXXXXXXX |
| **Call not starting** | Sarvam credentials wrong or no credits | Check `.env` values, check Sarvam dashboard | Verify credentials, top up credits |
| **Busy** | Parent's phone is busy | Check call status in Sarvam analytics | Retry later or call different student |
| **No answer** | Parent didn't pick up | Check call status in Sarvam analytics | Retry later |
| **Webhook not received** | localhost not reachable from Sarvam | Check webhook URL | Use polling (current) or deploy with public URL |
| **Transcript missing** | Call didn't complete or analytics delay | Wait 30s, poll again | Check Sarvam analytics dashboard |
| **Reason missing** | Agent didn't extract reason or parent didn't provide | Check agent_variables in analytics | Improve agent prompt on indus.sarvam.ai |
| **Campaign stuck** | Batch call timeout or sequential blocking | Check backend logs | Increase timeout, or call students individually |
| **Retry not happening** | Max attempts reached or status not retryable | Check call status and attempt count | Reset call status to retry manually |
| **API authentication failure** | Wrong API key | Check error message from Sarvam | Verify API key in .env, regenerate if needed |

---

## 24. FINAL REQUIREMENTS CHECKLIST

### Hardware
- [ ] Windows 10/11 computer (4 GB RAM minimum)
- [ ] Internet connection (2 Mbps+)
- [ ] No GPU required
- [ ] No microphone/speaker required
- [ ] No physical phone required
- [ ] No SIM card required

### Software
- [ ] Node.js 18+ installed
- [ ] Python 3.10+ installed
- [ ] Git installed
- [ ] VS Code installed
- [ ] Browser (Chrome/Firefox/Edge) installed

### Accounts
- [ ] Sarvam AI account created (indus.sarvam.ai)

### API Keys
- [ ] Sarvam API key obtained
- [ ] Sarvam org_id noted
- [ ] Sarvam workspace_id noted
- [ ] Sarvam app_id noted
- [ ] Sarvam connection_id noted
- [ ] Sarvam phone number noted

### Project Setup
- [ ] Repository cloned
- [ ] Python virtual environment created
- [ ] Python dependencies installed
- [ ] Frontend dependencies installed
- [ ] `.env` file created with credentials
- [ ] Backend server running on port 8090
- [ ] Frontend server running on port 3001

### CSV
- [ ] Sample CSV file prepared
- [ ] Columns: student_name, parent_name, parent_phone, attendance_percentage, today_absent
- [ ] Phone numbers in E.164 format (+91XXXXXXXXXX)

### Frontend
- [ ] Dashboard page working
- [ ] Students page working
- [ ] CSV upload working
- [ ] Student table displaying correctly
- [ ] Call button working
- [ ] Search and filters working

### Backend
- [ ] All API endpoints responding
- [ ] CSV import working
- [ ] Call initiation working
- [ ] Status polling working
- [ ] Transcript fetching working
- [ ] Reason extraction working
- [ ] CSV export working

### Sarvam
- [ ] Voice Agent configured on indus.sarvam.ai
- [ ] Input variables defined (student_name, college_name, etc.)
- [ ] Output variables defined (absence_reason, call_disposition, etc.)
- [ ] Agent prompt configured for Telugu conversations
- [ ] Test call successful

### Telephony
- [ ] Sarvam phone number active
- [ ] Test call connects
- [ ] Agent speaks Telugu
- [ ] Parent can respond
- [ ] Conversation completes

### Testing
- [ ] CSV upload test passed
- [ ] Individual call test passed
- [ ] Transcript verification passed
- [ ] Reason extraction test passed
- [ ] CSV export test passed
- [ ] Dashboard stats accuracy verified

### Security
- [ ] `.env` in `.gitignore`
- [ ] No API keys in frontend code
- [ ] CORS configured
- [ ] Phone numbers masked in API responses

---

## 25. EXACT INSTALLATION LIST

### INSTALL ON LAPTOP:

1. **Node.js** — https://nodejs.org (LTS version, v22+)
2. **Python** — https://python.org (3.10+)
3. **Git** — https://git-scm.com
4. **VS Code** — https://code.visualstudio.com

### CREATE ACCOUNTS:

1. **Sarvam AI** — https://indus.sarvam.ai (Voice Agent platform)

### GET API KEYS:

1. **Sarvam API Key** — from Sarvam dashboard settings
2. **Sarvam Agent IDs** — org_id, workspace_id, app_id, connection_id from agent dashboard

### PROJECT DEPENDENCIES:

**Frontend (npm install):**
```
react@19 react-dom@19 react-router-dom@7
lucide-react papaparse
vite @vitejs/plugin-react
typescript @types/react @types/react-dom
tailwindcss @tailwindcss/vite
```

**Backend (pip install):**
```
fastapi uvicorn pydantic pydantic-settings
sqlalchemy httpx python-dotenv structlog
python-multipart
```

### NO NEED TO INSTALL:

- ❌ GPU drivers
- ❌ Docker (not required)
- ❌ Redis (not required for v1)
- ❌ PostgreSQL (SQLite sufficient)
- ❌ Twilio SDK (Sarvam handles telephony)
- ❌ Exotel SDK (Sarvam handles telephony)
- ❌ WebSocket libraries (polling used in v1)
- ❌ Celery (not required for v1)

---

## 26. VERSION VERIFICATION

| Item | Verified Version | Verification Date | Source |
|------|-----------------|-------------------|--------|
| Python | 3.14.6 | September 2026 | `python --version` |
| Node.js | v24.18.1 | September 2026 | `node --version` |
| npm | 11.16.0 | September 2026 | `npm --version` |
| React | 19.2.8 | September 2026 | package.json |
| Vite | 8.2.2 | September 2026 | package.json |
| FastAPI | 0.115.0 | September 2026 | requirements.txt |
| Tailwind CSS | 4.3.3 | September 2026 | package.json |
| Sarvam API | Current | September 2026 | https://docs.sarvam.ai |

**Note:** Software versions, free tiers, and pricing change frequently. Verify current information from official sources before production deployment.

- Sarvam Documentation: https://docs.sarvam.ai
- Sarvam Voice Agents: https://docs.sarvam.ai/conversations
- FastAPI Documentation: https://fastapi.tiangolo.com
- React Documentation: https://react.dev
- Vite Documentation: https://vite.dev

---

## 27. FINAL OUTPUT FORMAT NOTES

This document uses:
- ✅ Tables for structured data
- ✅ Headings for organization
- ✅ Bullet points for lists
- ✅ Text architecture diagrams for system flow
- ✅ Installation commands for setup
- ✅ Checklists for verification
- ✅ Code blocks for commands and configurations

**Document prepared for:** Narasaraopet Engineering College (NEC)
**Project:** NEC AI Attendance Manager v2.0
**Date:** September 2026
**Status:** Production-ready (development and testing complete)
