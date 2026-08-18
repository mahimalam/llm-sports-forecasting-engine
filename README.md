# MatchIQ — Multi-League Football Match Center

![FastAPI](https://img.shields.io/badge/FastAPI-2.0+-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Astro](https://img.shields.io/badge/Astro-4.x-BC52EE?style=for-the-badge&logo=astro&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL_Mode-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green.svg?style=for-the-badge)

A modern, ad-free, high-performance football match center covering Europe's top competitions: **La Liga, Premier League, Serie A, Bundesliga, Ligue 1, and UEFA Champions League**.

Features real-time match tracking, starting lineups with pitch formations, live goal & card event timelines, full league standings, and lightweight standalone fan chat.

---

## Supported Competitions

| Competition | Code | Region |
|---|---|---|
| **La Liga** | `PD` | Spain |
| **Premier League** | `PL` | England |
| **Serie A** | `SA` | Italy |
| **Bundesliga** | `BL1` | Germany |
| **Ligue 1** | `FL1` | France |
| **UEFA Champions League** | `CL` | Europe |

---

## Key Features

- **Live Match Center**: Live scores, minute clock, and real-time event feeds.
- **Starting Lineups & Formations**: Official starting XI and substitute benches with shirt numbers and positions.
- **League Tables**: Comprehensive standings with UCL, UEL, and relegation zone indicators.
- **Standalone Match Chat**: Lightweight, nickname-based real-time room chat per match without third-party logins or social auth.
- **100% Free & Open**: No paywalls, no ads, no subscriptions. Supported by community donations.
- **Human-Crafted Aesthetics**: Clean, data-dense interface crafted with modern typography (Manrope & DM Sans), restrained colors, and zero AI-template clichés.

---

## System Architecture

```text
┌──────────────────────────────────────────────┐
│           Astro 4 Frontend (/web)            │
│  (Live Dashboard, Match Details, Standings)  │
└──────────────────────┬───────────────────────┘
                       │ HTTP / REST
┌──────────────────────┴───────────────────────┐
│              FastAPI Backend (/api)          │
│   (/api/matches, /api/standings, /api/chat)  │
└──────────────────────┬───────────────────────┘
                       │
       ┌───────────────┴───────────────┐
       │                               │
┌──────┴──────────────┐      ┌─────────┴─────────┐
│   SQLite (WAL) DB   │      │ Data Ingestion    │
│  (Matches, Teams,   │      │ (football-data.org│
│ Standings, Lineups) │      │   & ESPN feeds)   │
└─────────────────────┘      └───────────────────┘
```

---

## Project Structure

```text
.
├── api/                   # FastAPI backend services
│   ├── chat.py            # Standalone nickname chat & room buffer
│   ├── live.py            # Live score streams & polling
│   └── main.py            # Main FastAPI gateway & match endpoints
├── core/                  # Core analytics & data layer
│   ├── config.py          # Competition registry & environment config
│   ├── database.py        # SQLite WAL schema & table definitions
│   └── ingestion/         # Football data & live score ingestion adapters
│       ├── football_data.py # Multi-competition API adapter
│       └── live_scores.py   # Real-time multi-league score parser
├── web/                   # Astro 4 static & SSR frontend
│   └── src/
│       ├── layouts/       # BaseLayout.astro with design tokens
│       └── pages/         # Match dashboard, standings, live, and match/[id]
└── ops/                   # Deployment scripts, systemd units, nginx configuration
```

---

## Quick Start

### 1. Backend Setup

```bash
# Initialize Python environment
python3 -m venv .venv
source .venv/bin/activate
pip install fastapi uvicorn httpx pydantic

# Initialize database
python3 -c "from core.database import init_db; init_db(wipe_wc_data=True)"

# Run FastAPI server
uvicorn api.main:app --reload --port 8000
```

### 2. Frontend Setup (Astro)

```bash
cd web
npm install
npm run dev
```

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/competitions` | List all tracked European competitions |
| `GET` | `/api/matches?competition=PD` | Matches filtered by league code or status |
| `GET` | `/api/matches/today` | Today's fixtures across all leagues |
| `GET` | `/api/match/{id}` | Detailed match view (score, lineups, events, stats) |
| `GET` | `/api/matches/live` | Live scores across all leagues |
| `GET` | `/api/standings?competition=PL` | Full league table with positions and points |
| `POST` | `/api/chat/join` | Join match room with a nickname |
| `POST` | `/api/chat/send` | Send message to match chat room |
| `GET` | `/api/chat/messages?room={room}` | Retrieve chat history for room |

---

## License

Distributed under the MIT License. See `LICENSE` for details.
