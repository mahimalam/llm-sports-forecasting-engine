"""FastAPI gateway: multi-league matches, live scores, lineups, standings, and match details."""
import json
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from core.database import init_db, get_conn
from core.config import COMPETITIONS, COMPETITION_CODES, COMPETITION_IDS
from core.ingestion.live_scores import fetch_live_scores
from core.ingestion.football_data import (
    fetch_matches, fetch_standings, fetch_teams, fetch_match_details
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()

    # Periodic background task: sync active matches and scores
    async def score_sync_loop():
        while True:
            try:
                for comp in COMPETITIONS:
                    cid = comp["id"]
                    fetch_matches(cid)
                    await asyncio.sleep(2)
            except Exception as e:
                print(f"Background score sync loop error: {e}")
            await asyncio.sleep(300)  # every 5 minutes

    task = asyncio.create_task(score_sync_loop())
    yield
    task.cancel()


app = FastAPI(title="MatchIQ API", version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://vexp.me", "http://localhost:4321", "http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Chat router (standalone nickname-based)
from api.chat import router as chat_router
app.include_router(chat_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "matchiq-api"}


@app.get("/api/competitions")
def get_competitions():
    """List all supported football competitions."""
    conn = get_conn()
    rows = conn.execute("SELECT * FROM competitions ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/matches")
def get_matches(
    competition: str | None = None,
    status: str | None = None,
    limit: int = 50,
):
    """List matches with optional competition filter (code e.g. 'PD', 'PL', or ID)."""
    conn = get_conn()
    query = """
        SELECT m.id, m.competition_id, m.utc_date, m.status, m.home_score, m.away_score,
               m.matchday, m.stage, m.minute, m.venue,
               c.code as competition_code, c.name as competition_name, c.emblem_url as competition_emblem,
               t1.name as home_team, t1.short_name as home_short, t1.crest_url as home_crest,
               t2.name as away_team, t2.short_name as away_short, t2.crest_url as away_crest
        FROM matches m
        LEFT JOIN competitions c ON m.competition_id = c.id
        LEFT JOIN teams t1 ON m.home_team_id = t1.id
        LEFT JOIN teams t2 ON m.away_team_id = t2.id
        WHERE 1=1
    """
    params = []

    if competition:
        # Check if competition code or ID
        if competition.upper() in COMPETITION_CODES:
            comp_id = COMPETITION_CODES[competition.upper()]
            query += " AND m.competition_id = ?"
            params.append(comp_id)
        elif competition.isdigit():
            query += " AND m.competition_id = ?"
            params.append(int(competition))

    if status:
        query += " AND m.status = ?"
        params.append(status.upper())

    query += " ORDER BY m.utc_date ASC LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, tuple(params)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/matches/today")
def get_today_matches():
    """Get fixtures and results scheduled for today across all competitions."""
    conn = get_conn()
    rows = conn.execute("""
        SELECT m.id, m.competition_id, m.utc_date, m.status, m.home_score, m.away_score,
               m.matchday, m.stage, m.minute, m.venue,
               c.code as competition_code, c.name as competition_name, c.emblem_url as competition_emblem,
               t1.name as home_team, t1.short_name as home_short, t1.crest_url as home_crest,
               t2.name as away_team, t2.short_name as away_short, t2.crest_url as away_crest
        FROM matches m
        LEFT JOIN competitions c ON m.competition_id = c.id
        LEFT JOIN teams t1 ON m.home_team_id = t1.id
        LEFT JOIN teams t2 ON m.away_team_id = t2.id
        WHERE date(m.utc_date) = date('now')
           OR m.status IN ('IN_PROGRESS', 'LIVE', 'PAUSED')
        ORDER BY m.utc_date ASC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/match/{match_id}")
def get_match_detail(match_id: int):
    """Detailed view for a single match: score, teams, lineups, events, and stats."""
    conn = get_conn()
    match = conn.execute("""
        SELECT m.*,
               c.code as competition_code, c.name as competition_name, c.emblem_url as competition_emblem,
               t1.name as home_team, t1.short_name as home_short, t1.crest_url as home_crest,
               t2.name as away_team, t2.short_name as away_short, t2.crest_url as away_crest
        FROM matches m
        LEFT JOIN competitions c ON m.competition_id = c.id
        LEFT JOIN teams t1 ON m.home_team_id = t1.id
        LEFT JOIN teams t2 ON m.away_team_id = t2.id
        WHERE m.id = ?
    """, (match_id,)).fetchone()

    if not match:
        conn.close()
        raise HTTPException(404, "Match not found")

    # Fetch events
    events = conn.execute(
        "SELECT * FROM match_events WHERE match_id = ? ORDER BY id ASC",
        (match_id,)
    ).fetchall()

    # Fetch lineups
    lineups_rows = conn.execute(
        "SELECT * FROM match_lineups WHERE match_id = ? ORDER BY is_starter DESC, shirt_number ASC",
        (match_id,)
    ).fetchall()

    conn.close()

    # Organize lineups by home/away team
    home_starters = [dict(r) for r in lineups_rows if r["team_id"] == match["home_team_id"] and r["is_starter"]]
    home_subs = [dict(r) for r in lineups_rows if r["team_id"] == match["home_team_id"] and not r["is_starter"]]
    away_starters = [dict(r) for r in lineups_rows if r["team_id"] == match["away_team_id"] and r["is_starter"]]
    away_subs = [dict(r) for r in lineups_rows if r["team_id"] == match["away_team_id"] and not r["is_starter"]]

    raw = json.loads(match["raw_json"]) if match["raw_json"] else {}

    return {
        "match": dict(match),
        "events": [dict(e) for e in events],
        "lineups": {
            "home": {"starters": home_starters, "substitutes": home_subs},
            "away": {"starters": away_starters, "substitutes": away_subs},
        },
        "stats": raw.get("stats", {}),
    }


@app.get("/api/matches/live")
def get_live_scores_endpoint(league: str | None = None):
    """Real-time live scores across European leagues."""
    return fetch_live_scores(league)


@app.get("/api/standings")
def get_standings(competition: str | None = "PD"):
    """Get league table standings for a competition."""
    comp_id = 2014  # Default to La Liga
    if competition:
        if competition.upper() in COMPETITION_CODES:
            comp_id = COMPETITION_CODES[competition.upper()]
        elif competition.isdigit():
            comp_id = int(competition)

    conn = get_conn()
    comp_info = conn.execute("SELECT * FROM competitions WHERE id=?", (comp_id,)).fetchone()
    rows = conn.execute("""
        SELECT s.*, t.name as team_name, t.short_name, t.tla, t.crest_url
        FROM standings s
        JOIN teams t ON s.team_id = t.id
        WHERE s.competition_id = ?
        ORDER BY s.position ASC
    """, (comp_id,)).fetchall()
    conn.close()

    return {
        "competition": dict(comp_info) if comp_info else None,
        "table": [dict(r) for r in rows],
    }


@app.get("/api/teams")
def get_teams(competition: str | None = None):
    """List teams, optionally filtered by competition."""
    conn = get_conn()
    if competition and competition.upper() in COMPETITION_CODES:
        comp_id = COMPETITION_CODES[competition.upper()]
        rows = conn.execute("SELECT * FROM teams WHERE competition_id=? ORDER BY name", (comp_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM teams ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]
