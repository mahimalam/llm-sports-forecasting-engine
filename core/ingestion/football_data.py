"""football-data.org API adapter — Multi-competition football ingestion."""
import json
import httpx
from core.config import FOOTBALL_DATA_KEY, COMPETITION_IDS, COMPETITIONS
from core.database import get_conn

BASE_URL = "https://api.football-data.org/v4"


def _headers():
    if FOOTBALL_DATA_KEY:
        return {"X-Auth-Token": FOOTBALL_DATA_KEY}
    return {}


def fetch_teams(competition_id: int) -> list[dict]:
    """Fetch teams participating in a competition."""
    try:
        resp = httpx.get(
            f"{BASE_URL}/competitions/{competition_id}/teams",
            headers=_headers(),
            timeout=15,
        )
        if resp.status_code == 200:
            teams = resp.json().get("teams", [])
            _cache_teams(competition_id, teams)
            return teams
    except Exception as e:
        print(f"Error fetching teams for {competition_id}: {e}")
    return []


def _cache_teams(competition_id: int, teams: list[dict]):
    conn = get_conn()
    for t in teams:
        conn.execute(
            """INSERT INTO teams (id, name, short_name, tla, crest_url, competition_id)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
               name=excluded.name, short_name=excluded.short_name,
               tla=excluded.tla, crest_url=excluded.crest_url,
               competition_id=excluded.competition_id,
               updated_at=datetime('now')""",
            (t["id"], t.get("name", ""), t.get("shortName", ""),
             t.get("tla", ""), t.get("crest", ""), competition_id),
        )
    conn.commit()
    conn.close()


def fetch_matches(competition_id: int, matchday: int | None = None) -> list[dict]:
    """Fetch matches for a competition."""
    params = {}
    if matchday:
        params["matchday"] = matchday

    try:
        resp = httpx.get(
            f"{BASE_URL}/competitions/{competition_id}/matches",
            headers=_headers(),
            params=params,
            timeout=15,
        )
        if resp.status_code == 200:
            matches = resp.json().get("matches", [])
            _cache_matches(competition_id, matches)
            return matches
    except Exception as e:
        print(f"Error fetching matches for {competition_id}: {e}")
    return []


def _cache_matches(competition_id: int, matches: list[dict]):
    conn = get_conn()
    for m in matches:
        home_id = m.get("homeTeam", {}).get("id") if m.get("homeTeam") else None
        away_id = m.get("awayTeam", {}).get("id") if m.get("awayTeam") else None
        home_score = m.get("score", {}).get("fullTime", {}).get("home")
        away_score = m.get("score", {}).get("fullTime", {}).get("away")
        minute = m.get("minute")

        # Also ensure team records exist with crests if provided
        for side in ("homeTeam", "awayTeam"):
            t = m.get(side)
            if t and t.get("id"):
                conn.execute(
                    """INSERT INTO teams (id, name, short_name, tla, crest_url, competition_id)
                       VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET
                       name=coalesce(nullif(excluded.name, ''), teams.name),
                       crest_url=coalesce(nullif(excluded.crest_url, ''), teams.crest_url),
                       updated_at=datetime('now')""",
                    (t["id"], t.get("name", ""), t.get("shortName", ""),
                     t.get("tla", ""), t.get("crest", ""), competition_id)
                )

        conn.execute(
            """INSERT INTO matches (id, competition_id, home_team_id, away_team_id,
               utc_date, status, home_score, away_score, matchday, stage, minute,
               source, raw_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'football-data', ?)
               ON CONFLICT(id) DO UPDATE SET
               competition_id=excluded.competition_id,
               home_team_id=excluded.home_team_id,
               away_team_id=excluded.away_team_id,
               status=excluded.status,
               home_score=excluded.home_score,
               away_score=excluded.away_score,
               matchday=excluded.matchday,
               stage=excluded.stage,
               minute=excluded.minute,
               raw_json=excluded.raw_json,
               updated_at=datetime('now')""",
            (m["id"], competition_id, home_id, away_id, m["utcDate"], m["status"],
             home_score, away_score, m.get("matchday"), m.get("stage"),
             str(minute) if minute else None, json.dumps(m)),
        )
    conn.commit()
    conn.close()


def fetch_standings(competition_id: int) -> list[dict]:
    """Fetch league table standings for a competition."""
    try:
        resp = httpx.get(
            f"{BASE_URL}/competitions/{competition_id}/standings",
            headers=_headers(),
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            standings_groups = data.get("standings", [])
            if standings_groups:
                # Typically the total table is standings[0]["table"]
                table = standings_groups[0].get("table", [])
                season = data.get("season", {}).get("id", 0)
                _cache_standings(competition_id, season, table)
                return table
    except Exception as e:
        print(f"Error fetching standings for {competition_id}: {e}")
    return []


def _cache_standings(competition_id: int, season: int, table: list[dict]):
    conn = get_conn()
    for row in table:
        t = row.get("team", {})
        team_id = t.get("id")
        if not team_id:
            continue

        # Ensure team exists
        conn.execute(
            """INSERT INTO teams (id, name, short_name, tla, crest_url, competition_id)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
               name=coalesce(nullif(excluded.name, ''), teams.name),
               crest_url=coalesce(nullif(excluded.crest_url, ''), teams.crest_url)""",
            (team_id, t.get("name", ""), t.get("shortName", ""),
             t.get("tla", ""), t.get("crest", ""), competition_id)
        )

        conn.execute(
            """INSERT INTO standings (competition_id, team_id, position, played,
               won, drawn, lost, gf, ga, gd, points, form)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(competition_id, team_id) DO UPDATE SET
               position=excluded.position, played=excluded.played,
               won=excluded.won, drawn=excluded.drawn, lost=excluded.lost,
               gf=excluded.gf, ga=excluded.ga, gd=excluded.gd,
               points=excluded.points, form=excluded.form,
               updated_at=datetime('now')""",
            (competition_id, team_id, row.get("position", 0),
             row.get("playedGames", 0), row.get("won", 0),
             row.get("draw", 0), row.get("lost", 0),
             row.get("goalsFor", 0), row.get("goalsAgainst", 0),
             row.get("goalDifference", 0), row.get("points", 0),
             row.get("form", "")),
        )
    conn.commit()
    conn.close()


def fetch_match_details(match_id: int) -> dict | None:
    """Fetch detailed match stats, lineups, and live events."""
    try:
        resp = httpx.get(
            f"{BASE_URL}/matches/{match_id}",
            headers=_headers(),
            timeout=15,
        )
        if resp.status_code == 200:
            m = resp.json()
            _cache_match_details(match_id, m)
            return m
    except Exception as e:
        print(f"Error fetching match details for {match_id}: {e}")
    return None


def _cache_match_details(match_id: int, match_data: dict):
    conn = get_conn()
    # Save events/goals/cards if present
    # goals
    goals = match_data.get("goals", [])
    for g in goals:
        scorer = g.get("scorer", {}).get("name", "Goal")
        minute = str(g.get("minute", ""))
        team_id = g.get("team", {}).get("id")
        conn.execute(
            """INSERT INTO match_events (match_id, minute, type, player_name, team_id, detail)
               VALUES (?, ?, 'goal', ?, ?, ?)""",
            (match_id, minute, scorer, team_id, g.get("type", "REGULAR"))
        )

    # lineups if present
    lineups = match_data.get("lineups", [])
    for lineup in lineups:
        team_id = lineup.get("team", {}).get("id")
        formation = lineup.get("formation", "")
        # starters
        for player in lineup.get("startXI", []):
            conn.execute(
                """INSERT INTO match_lineups (match_id, team_id, player_name, position, shirt_number, is_starter, formation)
                   VALUES (?, ?, ?, ?, ?, 1, ?)""",
                (match_id, team_id, player.get("name", ""), player.get("position", ""),
                 player.get("shirtNumber", 0), formation)
            )
        # subs
        for player in lineup.get("substitutes", []):
            conn.execute(
                """INSERT INTO match_lineups (match_id, team_id, player_name, position, shirt_number, is_starter, formation)
                   VALUES (?, ?, ?, ?, ?, 0, ?)""",
                (match_id, team_id, player.get("name", ""), player.get("position", ""),
                 player.get("shirtNumber", 0), formation)
            )

    conn.commit()
    conn.close()


def sync_all_competitions():
    """Sync all configured leagues (standings, matches, teams)."""
    for comp in COMPETITIONS:
        cid = comp["id"]
        print(f"Syncing {comp['name']} ({comp['code']})...")
        fetch_teams(cid)
        fetch_standings(cid)
        fetch_matches(cid)
