# VoiceBill Architecture — PA Transport

**Status:** Implemented (v1 Mobile Web App + FastAPI Backend)  
**Business:** PA Transport (5/213 Veeramani Salai, OMR Road, Kandanchavadi 600096)  
**Primary workflow:** Tamil/English voice recording (in-memory) → Google STT → LLM structured extraction → human-editable bill session → A4 Paper Invoice (Print / PDF).

---

## 1. Purpose and Product Goals

VoiceBill replaces manual preparation of weekly freight bills for **PA Transport** (~20 hours/week across 4 billing days) with a voice-assisted, mobile-first billing workflow.

The system:
1. Captures microphone audio in the browser as 16 kHz mono PCM WAV in memory (**no audio files are stored on disk**).
2. Transcribes Tamil, English, and Tamil-English code-switched speech via Google Speech-to-Text (`ta-IN`, `en-IN`, `en-US`) using multi-hypothesis (`show_all=True`) output.
3. Extracts structured trip fields (`dc_number`, ordered `stops`/`route`, `price`, `date` in `dd-mm-YYYY`) in English via an OpenAI / Azure OpenAI LLM.
4. Persists bill sessions (chat-style **"New Bill"** and older saved bills) and individual trip entries (each tagged with `session_id` and `entry_date`) in SQLite.
5. Calculates invoice totals deterministically in Python using `Decimal`.
6. Allows inline editing of every field (`date`, `dc_number`, `route`, `price`) and adding/removing rows before printing or saving an A4 **PA TRANSPORT** paper invoice.

---

## 2. Architectural Principles

- **AI extracts; application code decides.** The LLM never calculates totals or assigns bill numbers; Python `Decimal` and SQLite handle all financial math and numbering.
- **Human review is mandatory.** Every extracted entry is editable inline in the mobile UI before printing the invoice.
- **Missing means missing.** Unknown fields remain `null` (or `[]` for `stops`) rather than being guessed.
- **Zero audio persistence.** Audio is streamed in RAM (`AudioContext` → `BytesIO` → Google STT) and discarded immediately after transcription.
- **Session isolation.** Each bill is a distinct session (`sessions` table), allowing multiple bills to be created and revisited like chat threads.

---

## 3. Technology Stack

| Concern | Choice | Notes |
| :--- | :--- | :--- |
| Frontend | React 18 + Vite | Mobile-first responsive UI + in-memory Web Audio recorder |
| Backend API | FastAPI + Uvicorn | Typed REST API and A4 HTML paper invoice endpoint |
| Validation | Pydantic v2 | Request/response schemas and `TripExtraction` |
| Database | SQLite (`voicebill.db`) | `sessions` and `entries` tables (`Decimal` string storage for prices) |
| Speech-to-Text | Google STT (`SpeechRecognition`) | Multilingual `ta-IN` / `en-IN` with top-K alternatives |
| LLM Extraction | Azure OpenAI / OpenAI (`openai` SDK) | JSON-mode structured extraction + English normalization |
| Paper Invoice | HTML/CSS (`@media print` A4) | Printable / Save-as-PDF A4 layout for PA Transport |
| Testing | Pytest + FastAPI `TestClient` | Unit and API tests with mocked STT/LLM |

---

## 4. High-Level System Architecture

```text
Mobile Browser (React + Vite)
  ├── AudioContext (16kHz mono WAV in RAM)
  ├── Bill Sessions Drawer ("+ New Bill" / Older Bills)
  └── Editable Invoice Cards + Bottom Total Bar
           │
           │ HTTP / JSON + multipart WAV (via Vite /api proxy)
           ▼
FastAPI Backend (backend/app/main.py)
  ├── routers/billing.py (/api/sessions, /voice, /entries, /paper)
  ├── services/stt_service.py  ──► Google Speech-to-Text (in-memory)
  ├── services/llm_service.py  ──► Azure OpenAI / OpenAI (JSON extraction)
  └── db.py                    ──► SQLite (sessions + entries, Decimal totals)
```

---

## 5. Project Structure

```text
truck-tally/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app, CORS, lifespan DB init
│   │   ├── config.py                # .env configuration (Azure OpenAI / OpenAI, DB path)
│   │   ├── db.py                    # SQLite schema, Decimal totals, session & entry CRUD
│   │   ├── schemas.py               # Pydantic schemas (TripExtraction, Session, Entry)
│   │   ├── routers/
│   │   │   └── billing.py           # REST API + A4 paper invoice endpoint
│   │   └── services/
│   │       ├── stt_service.py       # In-memory Google STT (no disk files)
│   │       └── llm_service.py       # LLM field extraction + dd-mm-YYYY normalization
│   └── tests/
│       └── test_billing.py          # Pytest suite
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js               # Proxies /api -> http://127.0.0.1:8000
│   └── src/
│       ├── main.jsx
│       ├── App.jsx                  # Mobile-first UI + Sessions drawer + Invoice cards
│       ├── api.js                   # Backend API client
│       ├── audio.js                 # In-memory 16kHz WAV microphone recorder
│       └── styles.css               # Mobile-first dark UI styles
├── .env.example
├── .gitignore
├── requirements.txt
├── run.sh                           # Starts FastAPI + Vite dev server together
└── theone.ipynb                     # Initial R&D prototype notebook
```

---

## 6. Data Model (SQLite)

### `sessions`
Stores each billing session (like a chat thread for one invoice).

| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | TEXT (UUID) | Primary key |
| `title` | TEXT | Session label (e.g. `Bill INV-20261130-001` or customer name) |
| `customer_name` | TEXT | Bill To customer (default `Walk-in / Cash`) |
| `bill_number` | TEXT | Sequential daily bill number (`INV-YYYYMMDD-###`) |
| `created_at` | TEXT | `dd-mm-YYYY HH:MM` |
| `updated_at` | TEXT | `dd-mm-YYYY HH:MM` |

### `entries`
Stores every trip line item, linked to its parent session and date.

| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | INTEGER | Primary key (autoincrement) |
| `session_id` | TEXT | Foreign key → `sessions(id)` (`ON DELETE CASCADE`) |
| `entry_date` | TEXT | `dd-mm-YYYY` |
| `dc_number` | TEXT | Delivery Challan (DC) number |
| `stops_json` | TEXT | JSON array of ordered English stops/checkpoints |
| `route` | TEXT | Formatted route (`Stop 1 → Stop 2 → ...`) |
| `price` | TEXT | Decimal string (`NUMERIC`-safe for exact `Decimal` sums) |
| `transcript` | TEXT | Source Google STT transcript |
| `created_at` | TEXT | `dd-mm-YYYY HH:MM` |

---

## 7. API Endpoints

All API routes are under `/api`:

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Liveness check |
| `GET` | `/api/sessions` | List all bill sessions (with entry count and `Decimal` total) |
| `POST` | `/api/sessions` | Create a new bill session |
| `GET` | `/api/sessions/{session_id}` | Retrieve a session and its entries |
| `PATCH` | `/api/sessions/{session_id}` | Update session `title` or `customer_name` |
| `DELETE` | `/api/sessions/{session_id}` | Delete a session and its entries |
| `POST` | `/api/sessions/{session_id}/voice` | Transcribe in-memory WAV, extract fields, and add entry |
| `POST` | `/api/sessions/{session_id}/entries` | Add a manual entry row |
| `PATCH` | `/api/sessions/{session_id}/entries/{entry_id}` | Inline-edit `date`, `dc_number`, `route`, or `price` |
| `DELETE` | `/api/sessions/{session_id}/entries/{entry_id}` | Remove an entry row |
| `GET` | `/api/sessions/{session_id}/paper` | Render printable A4 **PA TRANSPORT** paper invoice |

---

## 8. Future Production Hardening

- Serve `frontend/dist` directly from FastAPI behind HTTPS (single-service deployment on Railway/Render/Fly.io) with a PWA manifest for home-screen installation.
- Add owner PIN/authentication before exposing on a public URL.
- Migrate SQLite to PostgreSQL if multi-device concurrency is required.
