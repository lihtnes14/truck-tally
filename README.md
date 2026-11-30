# PA Transport — VoiceBill

A mobile-first **Voice-to-Invoice** web app built for **PA Transport** to replace ~20 hours/week of manual Tamil/English freight billing.

## Features
- **In-memory Voice Recording**: Captures 16 kHz mono WAV audio in the browser and transcribes via **Google Speech-to-Text** (`ta-IN`, `en-IN`, `en-US`) without storing audio files on disk.
- **LLM Structured Extraction**: Extracts `dc_number`, multi-checkpoint `stops`/`route` (e.g. `Unit A → Guindy → Unit B`), `price`, and `date` (`dd-mm-YYYY`) in English.
- **Chat-Style Bill Sessions**: Create new bill sessions (`+ New Bill`) while keeping older bills saved in SQLite (`sessions` and `entries` tables).
- **Inline Editing & Deterministic Totals**: Edit any entry field (`date`, `dc_number`, `route`, `price`), add/remove rows, and calculate totals using Python `Decimal`.
- **A4 Paper Invoice**: Print-ready / Save-as-PDF A4 invoice formatted for **PA TRANSPORT**.

## Setup

1. **Configure environment variables**:
   ```bash
   cp .env.example .env
   # Add your AZURE_OPENAI_API_KEY / AZURE_OPENAI_ENDPOINT (or OPENAI_API_KEY)
   ```

2. **Install Python dependencies**:
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

3. **Install Frontend dependencies**:
   ```bash
   cd frontend && npm install
   ```

## Run Locally
```bash
./run.sh
```
- Backend API: `http://localhost:8000`
- Mobile Web UI: `http://localhost:5173`

### Test on Android Phone over USB
```bash
adb reverse tcp:5173 tcp:5173
./run.sh
```
Open `http://localhost:5173` in Chrome on your phone.

## Run Tests
```bash
cd backend && ../.venv/bin/python -m pytest tests -v
```
